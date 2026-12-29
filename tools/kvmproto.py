"""Serial protocol: COBS(type | payload | crc16) followed by 0x00.

Keep in step with firmware/src/proto.h.
"""
import binascii
import struct

MSG_KEYBOARD = 0x01
MSG_MOUSE_ABS = 0x02
MSG_MOUSE_REL = 0x03
MSG_SWITCH = 0x04
MSG_HEARTBEAT = 0x05
MSG_RELEASE_ALL = 0x06
MSG_STATUS = 0x81


def crc16(data):
    """CRC-16/CCITT-FALSE, as two bytes, high first."""
    return binascii.crc_hqx(data, 0xFFFF).to_bytes(2, "big")


def cobs_encode(data):
    out, block = bytearray(), bytearray()
    for byte in data:
        if byte:
            block.append(byte)
        else:
            out += bytes([len(block) + 1]) + block
            block.clear()
    return bytes(out + bytes([len(block) + 1]) + block)


def cobs_decode(data):
    out, i = bytearray(), 0
    while i < len(data):
        code = data[i]
        if code == 0 or i + code > len(data):
            return None
        out += data[i + 1:i + code]
        i += code
        if i < len(data):
            out.append(0)
    return bytes(out)


def encode(msg_type, payload=b""):
    raw = bytes([msg_type]) + payload
    return cobs_encode(raw + crc16(raw)) + b"\x00"


def decode(frame):
    """Take one frame without its 0x00. Return (type, payload) or None."""
    raw = cobs_decode(frame)
    if raw is None or len(raw) < 3 or crc16(raw[:-2]) != raw[-2:]:
        return None
    return raw[0], raw[1:-2]


def keyboard(modifiers=0, keys=()):
    six = (list(keys) + [0] * 6)[:6]
    return encode(MSG_KEYBOARD, bytes([modifiers] + six))


def mouse_abs(x, y, buttons=0, wheel=0):
    """x and y are fractions of the screen, 0.0 to 1.0."""
    px = round(min(max(x, 0.0), 1.0) * 32767)
    py = round(min(max(y, 0.0), 1.0) * 32767)
    return encode(MSG_MOUSE_ABS, struct.pack("<BHHb", buttons, px, py, wheel))


def mouse_rel(dx, dy, buttons=0, wheel=0):
    return encode(MSG_MOUSE_REL, struct.pack("<Bbbb", buttons, dx, dy, wheel))


def switch(which, milliseconds):
    """which: 0 = power, 1 = reset."""
    return encode(MSG_SWITCH, struct.pack("<BH", which, milliseconds))
