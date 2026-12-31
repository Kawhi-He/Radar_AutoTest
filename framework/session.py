import logging
import math
import threading
from contextlib import contextmanager
from time import perf_counter

logger = logging.getLogger(__name__)


class DeviceSession:
    def __init__(self, device, *, lin_channel=0, lin_bitrate=19200):
        self.device = device
        self.lin_channel = lin_channel
        self.lin_bitrate = lin_bitrate
        self.connected = False
        self.healthy = True
        self.can_config = None
        self._lin_io_lock = threading.RLock()
        self._lin_tx_lock = threading.RLock()
        self._keepalive_active = False
        self._keepalive_read_ids = set()
        self._keepalive_paused_read_ids = set()
        self._keepalive_worker = None

    def connect(self):
        if self.connected:
            return
        started = perf_counter()
        try:
            self.device.open()
            self.device.init_lin(self.lin_channel, self.lin_bitrate, master=True)
        except BaseException:
            try:
                self.device.close()
            except Exception:
                logger.exception("Failed to close device after connection failure")
            raise
        self.connected = True
        logger.info("Device connected once; LIN channel=%d bitrate=%d; elapsed=%.3fs",
                    self.lin_channel, self.lin_bitrate, perf_counter() - started)

    def close(self):
        try:
            self.device.close()
        finally:
            self.connected = False

    def require_healthy(self):
        if not self.connected or not self.healthy:
            raise RuntimeError("Device session is not available; refusing further tests")

    def drain_lin(self):
        self.require_healthy()
        started = perf_counter()
        try:
            count = 0
            for attempt in range(10):
                with self._lin_io_lock:
                    frames = self.device.receive_lin(
                        self.lin_channel, max_frames=100
                    )
                count += len(frames)
                if len(frames) < 100:
                    logger.info("LIN receive queue drained: %d frames, elapsed=%.3fs",
                                count, perf_counter() - started)
                    return
            raise RuntimeError("LIN receive queue did not drain within 1000 frames")
        except Exception:
            self.healthy = False
            raise

    def write_lin(self, frame_id, data, *, enhanced_checksum=False):
        """Write one LIN frame while serializing access to the adapter.

        Args:
            frame_id: Six-bit LIN frame identifier.
            data: Frame payload bytes.
            enhanced_checksum: Whether to use enhanced checksum.
        Returns:
            None after the native write succeeds.
        Author: Kawhi.He.
        """
        self.require_healthy()
        with self._lin_tx_lock, self._lin_io_lock:
            if enhanced_checksum:
                self.device.lin_write(
                    self.lin_channel, frame_id, data,
                    enhanced_checksum=True,
                )
            else:
                self.device.lin_write(self.lin_channel, frame_id, data)

    def read_lin(self, frame_id):
        """Read one LIN frame while serializing access to the adapter.

        Args:
            frame_id: Six-bit LIN frame identifier to poll.
        Returns:
            Received payload bytes.
        Author: Kawhi.He.
        """
        self.require_healthy()
        current_thread = threading.current_thread()
        with self._lin_io_lock:
            if (
                frame_id in self._keepalive_paused_read_ids
                and current_thread is self._keepalive_worker
            ):
                return b""
            if (
                frame_id in self._keepalive_read_ids
                and current_thread is not self._keepalive_worker
                and frame_id not in self._keepalive_paused_read_ids
            ):
                raise RuntimeError(
                    f"LIN frame 0x{frame_id:02X} is polled by keepalive"
                )
            return self.device.lin_read(self.lin_channel, frame_id)

    @contextmanager
    def lin_transmit_transaction(self):
        """Keep a multi-frame LIN transmission contiguous.

        Args:
            None.
        Returns:
            A context that excludes keepalive writes during transmission.
        Author: Kawhi.He.
        """
        self.require_healthy()
        with self._lin_tx_lock:
            yield

    @contextmanager
    def lin_frame_transaction(self, read_frame_ids=()):
        """Reserve LIN I/O against keepalive for a foreground frame exchange.

        Args:
            read_frame_ids: Frame IDs the foreground thread will poll while
                holding this transaction.
        Returns:
            A context that pauses keepalive reads of reserved IDs and
            serializes each LIN operation until the context exits.
        Author: Kawhi.He.
        """
        self.require_healthy()
        frame_ids = set(read_frame_ids)
        if any(type(frame_id) is not int or not 0 <= frame_id <= 0x3F
               for frame_id in frame_ids):
            raise ValueError(
                "reserved LIN frame IDs must be integers in 0..63"
            )
        self._lin_tx_lock.acquire()
        self._lin_io_lock.acquire()
        previous_read_ids = self._keepalive_paused_read_ids
        self._keepalive_paused_read_ids = previous_read_ids | frame_ids
        try:
            yield
        finally:
            self._keepalive_paused_read_ids = previous_read_ids
            self._lin_io_lock.release()
            self._lin_tx_lock.release()

    @contextmanager
    def keep_lin_active(
        self, frames, *, interval_s=None, cycle_interval_s=None,
    ):
        """Cycle LIN frames in a worker while the caller runs other work.

        Args:
            frames: Non-empty iterable of write pairs (frame_id, payload),
                explicit write tuples ("write", frame_id, payload), or read
                tuples ("read", frame_id). Read responses are discarded.
            interval_s: Positive delay between successive operations. Retained
                for compatibility with existing schedules.
            cycle_interval_s: Optional positive start-to-start period for the
                complete schedule; operations within a cycle run consecutively.
        Returns:
            A context manager that stops and joins the worker on exit.
        Raises:
            ValueError: If the schedule or interval is invalid.
            RuntimeError: If a keepalive frame write fails.
        Author: Kawhi.He.
        """
        self.require_healthy()
        if (interval_s is None) == (cycle_interval_s is None):
            raise ValueError(
                "provide exactly one of interval_s or cycle_interval_s"
            )
        delay_s = interval_s if interval_s is not None else cycle_interval_s
        if (isinstance(delay_s, bool)
                or not isinstance(delay_s, (int, float))
                or not math.isfinite(delay_s) or delay_s <= 0):
            raise ValueError(
                "the keepalive interval must be finite and positive"
            )
        try:
            schedule = []
            for item in frames:
                if not isinstance(item, (tuple, list)):
                    raise ValueError("each LIN schedule item must be a tuple")
                if len(item) == 2 and isinstance(item[0], str):
                    operation, frame_id = item
                    data = None
                    enhanced_checksum = False
                elif len(item) == 2:
                    frame_id, payload = item
                    operation, data = "write", bytes(payload)
                    enhanced_checksum = False
                elif len(item) == 3 and type(item[0]) is int:
                    frame_id, payload, enhanced_checksum = item
                    operation, data = "write", bytes(payload)
                elif len(item) in (3, 4):
                    operation, frame_id, payload = item[:3]
                    data = bytes(payload)
                    enhanced_checksum = (
                        item[3] if len(item) == 4 else False
                    )
                else:
                    raise ValueError("invalid LIN schedule item")
                if operation == "read":
                    if len(item) != 2 or data is not None:
                        raise ValueError(
                            "read items must be ('read', frame_id)"
                        )
                elif operation == "write":
                    if data is None:
                        raise ValueError(
                            "write items must include a payload"
                        )
                    if type(enhanced_checksum) is not bool:
                        raise ValueError(
                            "enhanced_checksum must be a boolean"
                        )
                else:
                    raise ValueError(
                        "LIN schedule operation must be read/write"
                    )
                schedule.append(
                    (operation, frame_id, data, enhanced_checksum)
                )
            schedule = tuple(schedule)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "frames must be an iterable of (frame_id, bytes) pairs"
            ) from exc
        if not schedule:
            raise ValueError("frames must contain at least one frame")
        for operation, frame_id, data, enhanced_checksum in schedule:
            if type(frame_id) is not int or not 0 <= frame_id <= 0x3F:
                raise ValueError("frame IDs must be integers in 0..63")
            if frame_id in (0x3C, 0x3D):
                raise ValueError(
                    "LIN diagnostic IDs 0x3C and 0x3D are reserved"
                )
            if operation == "write" and not 1 <= len(data) <= 8:
                raise ValueError("LIN frame payloads must contain 1..8 bytes")

        stop_event = threading.Event()
        failures = []

        def send_schedule():
            while not stop_event.is_set():
                cycle_started = perf_counter()
                for operation, frame_id, data, enhanced_checksum in schedule:
                    if stop_event.is_set():
                        return
                    try:
                        if operation == "write":
                            self.write_lin(
                                frame_id, data,
                                enhanced_checksum=enhanced_checksum,
                            )
                        else:
                            try:
                                self.read_lin(frame_id)
                            except RuntimeError as exc:
                                if not (
                                    getattr(exc, "operation", None)
                                    == "LIN_EX_MasterRead"
                                    and getattr(exc, "code", None) == 0
                                ):
                                    raise
                    except (
                        RuntimeError, ValueError, OSError, TypeError,
                    ) as exc:
                        failures.append(exc)
                        self.healthy = False
                        logger.exception(
                            "LIN keepalive failed on frame 0x%02X", frame_id
                        )
                        stop_event.set()
                        return
                    if (interval_s is not None
                            and stop_event.wait(interval_s)):
                        return
                if cycle_interval_s is not None:
                    remaining = cycle_interval_s - (
                        perf_counter() - cycle_started
                    )
                    if remaining > 0 and stop_event.wait(remaining):
                        return

        worker = threading.Thread(
            target=send_schedule, name="lin-keepalive", daemon=True
        )
        if self._keepalive_active:
            raise RuntimeError("a LIN keepalive schedule is already active")
        self._keepalive_active = True
        self._keepalive_read_ids = {
            frame_id for operation, frame_id, _, _ in schedule
            if operation == "read"
        }
        self._keepalive_worker = worker
        try:
            worker.start()
        except Exception:
            self._keepalive_active = False
            self._keepalive_read_ids.clear()
            self._keepalive_worker = None
            raise
        try:
            yield
        finally:
            stop_event.set()
            worker.join()
            self._keepalive_active = False
            self._keepalive_read_ids.clear()
            self._keepalive_worker = None
        if failures:
            raise RuntimeError("LIN keepalive worker failed") from failures[0]

    def read_sn(self, timeout_ms):
        self.require_healthy()
        if self._keepalive_active:
            raise RuntimeError(
                "read_sn cannot run during keepalive; use lin.exchange instead"
            )
        started = perf_counter()
        logger.info("LIN UDS request channel=%d NAD=0x6F SID=22 DID=F100", self.lin_channel)
        try:
            result = self.device.lin_uds_request(self.lin_channel, b"\x22\xf1\x00", timeout_ms=timeout_ms)
        except Exception:
            self.healthy = False
            logger.exception("LIN UDS request failed; session marked unhealthy")
            raise
        logger.info("LIN UDS response length=%d elapsed=%.3fs", len(result), perf_counter() - started)
        return result

    def prepare_can(self, channel, bitrate, termination):
        self.require_healthy()
        config = (channel, bitrate, termination)
        if self.can_config is not None and self.can_config != config:
            raise RuntimeError("Only one CAN configuration is supported per session")
        if self.can_config is None:
            try:
                self.device.init_can(channel, bitrate, termination)
                self.device.start_receive(channel)
            except Exception:
                self.healthy = False
                raise
            self.can_config = config
        self.clear_can()

    def clear_can(self):
        self.require_healthy()
        if self.can_config is None:
            raise RuntimeError("CAN channel is not initialized")
        try:
            self.device.clear_can(self.can_config[0])
            logger.info("CAN receive buffer cleared for channel %d", self.can_config[0])
        except Exception:
            self.healthy = False
            raise