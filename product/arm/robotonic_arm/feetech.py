"""Feetech STS servo bus (STS3215, STS3250): the packet protocol, nothing else.

Written from the Feetech/Waveshare ST memory table (https://docs.waveshare.com/Memory_Map_Explanation/ST_Servo_Memory_Map_Explanation)
and LeRobot's register table (lerobot/motors/feetech/tables.py). Little endian; positions and speeds use
bit 15 as the sign bit, the load uses bit 10, the homing offset bit 11.

    packet:  FF FF  id  len  instruction  params...  checksum      len = len(params) + 2
    reply:   FF FF  id  len  error        params...  checksum      checksum = ~(id + len + ... ) & 0xFF

We talk to it directly with pyserial instead of through LeRobot because the geared joints need multi-turn
position mode (the servo turns 3 to 14 times per joint stroke), which LeRobot's calibration does not handle.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

PING, READ, WRITE, SYNC_WRITE = 0x01, 0x02, 0x03, 0x83
BROADCAST = 0xFE
MODELS = {777: "sts3215", 2825: "sts3250"}  # Model_Number register, from LeRobot's MODEL_NUMBER_TABLE
TICKS_PER_TURN = 4096


@dataclass(frozen=True)
class Reg:
    addr: int
    size: int
    sign_bit: int | None = None
    eeprom: bool = False


# fmt: off
MODEL_NUMBER   = Reg(3, 2, eeprom=True)
ID             = Reg(5, 1, eeprom=True)
MIN_POS_LIMIT  = Reg(9, 2, eeprom=True)    # both 0 = multi-turn position mode
MAX_POS_LIMIT  = Reg(11, 2, eeprom=True)
MAX_TEMP       = Reg(13, 1, eeprom=True)
MAX_VOLT       = Reg(14, 1, eeprom=True)   # 0.1 V
MIN_VOLT       = Reg(15, 1, eeprom=True)
HOMING_OFFSET  = Reg(31, 2, 11, eeprom=True)
MODE           = Reg(33, 1, eeprom=True)   # 0 position, 1 speed, 2 PWM, 3 step
TORQUE_ENABLE  = Reg(40, 1)
ACCELERATION   = Reg(41, 1)                # 100 steps/s^2 per unit, 0 = no ramp
GOAL_POSITION  = Reg(42, 2, 15)
GOAL_VELOCITY  = Reg(46, 2, 15)            # steps/s
TORQUE_LIMIT   = Reg(48, 2)                # 0.1 % of full torque, RAM: back to Max_Torque at power up
LOCK           = Reg(55, 1)                # 0 = EEPROM writes are kept
PRESENT_POS    = Reg(56, 2, 15)
PRESENT_SPEED  = Reg(58, 2, 15)
PRESENT_LOAD   = Reg(60, 2, 10)            # 0.1 % duty
PRESENT_VOLT   = Reg(62, 1)                # 0.1 V
PRESENT_TEMP   = Reg(63, 1)                # deg C
STATUS         = Reg(65, 1)                # error bits, below
MOVING         = Reg(66, 1)
PRESENT_CURRENT = Reg(69, 2)               # 6.5 mA per unit (Feetech STS manual)
# fmt: on

STATUS_BITS = {0: "voltage out of range", 1: "magnetic encoder fault", 2: "too hot", 3: "over current", 5: "overload"}
CURRENT_MA_PER_UNIT = 6.5


class BusError(Exception):
    pass


def encode(value: int, reg: Reg) -> list[int]:
    v = int(round(value))
    if reg.sign_bit is not None:
        mag = abs(v)
        if mag >= 1 << reg.sign_bit:
            raise ValueError(f"{value} does not fit register {reg.addr} (max {(1 << reg.sign_bit) - 1})")
        v = mag | (1 << reg.sign_bit) if v < 0 else mag
    elif not 0 <= v < 1 << (8 * reg.size):
        raise ValueError(f"{value} does not fit register {reg.addr}")
    return [(v >> (8 * i)) & 0xFF for i in range(reg.size)]


def decode(data: bytes | list[int], reg: Reg) -> int:
    v = sum(b << (8 * i) for i, b in enumerate(data))
    if reg.sign_bit is not None and v & (1 << reg.sign_bit):
        v = -(v & ((1 << reg.sign_bit) - 1))
    return v


def checksum(body: list[int]) -> int:
    return (~sum(body)) & 0xFF


def packet(servo_id: int, instruction: int, params: list[int]) -> bytes:
    body = [servo_id, len(params) + 2, instruction, *params]
    return bytes([0xFF, 0xFF, *body, checksum(body)])


def status_errors(status: int) -> list[str]:
    return [txt for bit, txt in STATUS_BITS.items() if status & (1 << bit)]


class ServoBus:
    """One serial port with a chain of servos. `port` is a pyserial-like object (write, read, reset_input_buffer)."""

    def __init__(self, port, name: str = "bus", retries: int = 2):
        self.port, self.name, self.retries = port, name, retries

    @classmethod
    def open(cls, device: str, baud: int = 1_000_000) -> "ServoBus":
        import serial  # pyserial

        return cls(serial.Serial(device, baud, timeout=0.02), name=device)

    def close(self) -> None:
        self.port.close()

    # ------------------------------------------------------------ transport
    def _txrx(self, servo_id: int, instruction: int, params: list[int], reply: bool = True) -> tuple[int, bytes] | None:
        last = None
        for _ in range(self.retries + 1):
            self.port.reset_input_buffer()
            self.port.write(packet(servo_id, instruction, params))
            if not reply or servo_id == BROADCAST:
                return None
            try:
                return self._read_status(servo_id)
            except BusError as e:
                last = e
        raise last

    def _read_status(self, servo_id: int) -> tuple[int, bytes]:
        head = self.port.read(4)
        # skip noise before the header
        while len(head) == 4 and head[:2] != b"\xff\xff":
            more = self.port.read(1)
            if not more:
                break
            head = head[1:] + more
        if len(head) < 4 or head[:2] != b"\xff\xff":
            raise BusError(f"{self.name}: no reply from servo {servo_id}")
        sid, length = head[2], head[3]
        rest = self.port.read(length)
        if len(rest) < length:
            raise BusError(f"{self.name}: short reply from servo {servo_id}")
        body = [sid, length, *rest[:-1]]
        if checksum(body) != rest[-1]:
            raise BusError(f"{self.name}: bad checksum from servo {servo_id}")
        if sid != servo_id:
            raise BusError(f"{self.name}: asked servo {servo_id}, servo {sid} answered (two servos with one id?)")
        return rest[0], bytes(rest[1:-1])

    # ------------------------------------------------------------ instructions
    def ping(self, servo_id: int) -> int | None:
        """The servo's model number, or None when nobody answers."""
        try:
            self._txrx(servo_id, PING, [])
            return self.read(servo_id, MODEL_NUMBER)
        except BusError:
            return None

    def read(self, servo_id: int, reg: Reg) -> int:
        _, data = self._txrx(servo_id, READ, [reg.addr, reg.size])
        if len(data) != reg.size:
            raise BusError(f"{self.name}: servo {servo_id} sent {len(data)} bytes for register {reg.addr}")
        return decode(data, reg)

    def write(self, servo_id: int, reg: Reg, value: int) -> None:
        self._txrx(servo_id, WRITE, [reg.addr, *encode(value, reg)])

    def write_eeprom(self, servo_id: int, reg: Reg, value: int) -> None:
        """EEPROM registers (id, limits, mode, offset) only keep a value after power off when Lock is 0."""
        self.write(servo_id, LOCK, 0)
        try:
            self.write(servo_id, reg, value)
            time.sleep(0.01)
        finally:
            self.write(servo_id, LOCK, 1)

    def sync_write(self, reg: Reg, values: dict[int, int]) -> None:
        """One packet sets the same register on several servos (no reply)."""
        if not values:
            return
        params = [reg.addr, reg.size]
        for sid, v in values.items():
            params += [sid, *encode(v, reg)]
        self._txrx(BROADCAST, SYNC_WRITE, params, reply=False)
