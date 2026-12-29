#include "proto.h"

// CRC-16/CCITT-FALSE, sent high byte first.
static uint16_t crc16(const uint8_t *data, size_t len) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint16_t)(data[i] << 8);
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

// Frames are far shorter than 254 bytes, so COBS never needs a 0xFF block.
static size_t cobs_decode(const uint8_t *in, size_t len, uint8_t *out, size_t max) {
    size_t i = 0, n = 0;
    while (i < len) {
        uint8_t code = in[i++];
        if (code == 0 || i + code - 1 > len) return 0;
        for (uint8_t j = 1; j < code; ++j) {
            if (n >= max) return 0;
            out[n++] = in[i++];
        }
        if (i < len) {
            if (n >= max) return 0;
            out[n++] = 0;
        }
    }
    return n;
}

size_t proto_rx_byte(proto_rx_t *rx, uint8_t byte, uint8_t *out) {
    if (byte != 0) {
        if (rx->len < sizeof(rx->buf)) rx->buf[rx->len++] = byte;
        else rx->overflow = 1;
        return 0;
    }
    size_t n = rx->overflow ? 0 : cobs_decode(rx->buf, rx->len, out, PROTO_MAX_DECODED);
    rx->len = 0;
    rx->overflow = 0;
    if (n < 3 || crc16(out, n - 2) != (uint16_t)((out[n - 2] << 8) | out[n - 1])) return 0;
    return n - 2;
}

size_t proto_encode(uint8_t type, const uint8_t *payload, size_t len, uint8_t *frame) {
    uint8_t raw[PROTO_MAX_DECODED];
    if (len + 3 > sizeof(raw)) return 0;
    raw[0] = type;
    for (size_t i = 0; i < len; ++i) raw[1 + i] = payload[i];
    uint16_t crc = crc16(raw, 1 + len);
    raw[1 + len] = (uint8_t)(crc >> 8);
    raw[2 + len] = (uint8_t)crc;

    size_t code_at = 0, n = 1;
    uint8_t code = 1;
    for (size_t i = 0; i < len + 3; ++i) {
        if (raw[i] == 0) {
            frame[code_at] = code;
            code_at = n++;
            code = 1;
        } else {
            frame[n++] = raw[i];
            ++code;
        }
    }
    frame[code_at] = code;
    frame[n++] = 0;
    return n;
}
