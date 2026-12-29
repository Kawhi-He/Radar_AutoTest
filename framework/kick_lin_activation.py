"""Approved Kick LIN activation schedule derived from the project LDF.

Author: Kawhi.He.
"""

KICK_LIN_NORMAL_SCHEDULE = (
    ("write", 0x13, bytes.fromhex("20 00 00 00 00 00 00 11"), True),
    ("read", 0x15),
    ("read", 0x14),
    ("write", 0x16, bytes.fromhex("00 00 FF FF 00 00 00 00"), True),
    ("read", 0x17),
    ("write", 0x18, bytes.fromhex("FF FF 00 00 00 00 00 00"), True),
)

KICK_LIN_SLOT_INTERVAL_S = 0.010
KICK_LIN_WARMUP_S = 10.0
