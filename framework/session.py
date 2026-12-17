import logging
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
                frames = self.device.receive_lin(self.lin_channel, max_frames=100)
                count += len(frames)
                if len(frames) < 100:
                    logger.info("LIN receive queue drained: %d frames, elapsed=%.3fs",
                                count, perf_counter() - started)
                    return
            raise RuntimeError("LIN receive queue did not drain within 1000 frames")
        except Exception:
            self.healthy = False
            raise

    def read_sn(self, timeout_ms):
        self.require_healthy()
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