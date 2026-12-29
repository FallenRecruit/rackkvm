// Serial protocol: COBS(type | payload | crc16) followed by 0x00.
// Keep in step with tools/kvmproto.py.
#pragma once

#include <stddef.h>
#include <stdint.h>

#define MSG_KEYBOARD    0x01  // modifiers, 6 key codes
#define MSG_MOUSE_ABS   0x02  // buttons, x u16le, y u16le, wheel i8
#define MSG_MOUSE_REL   0x03  // buttons, dx i8, dy i8, wheel i8
#define MSG_SWITCH      0x04  // which (0 power, 1 reset), duration ms u16le
#define MSG_HEARTBEAT   0x05  // none
#define MSG_RELEASE_ALL 0x06  // none
#define MSG_STATUS      0x81  // leds, usb, keyboard leds, firmware version

#define PROTO_MAX_DECODED 16
#define PROTO_MAX_FRAME   (PROTO_MAX_DECODED + 2)  // COBS byte and delimiter

typedef struct {
    uint8_t buf[PROTO_MAX_FRAME];
    size_t len;
    int overflow;
} proto_rx_t;

// Feed one received byte. Returns the decoded length (type + payload, CRC
// removed) when a valid frame completes, otherwise 0. `out` must hold
// PROTO_MAX_DECODED bytes.
size_t proto_rx_byte(proto_rx_t *rx, uint8_t byte, uint8_t *out);

// Build a frame including the trailing 0x00. Returns its length, or 0 if the
// payload is too long. `frame` must hold PROTO_MAX_FRAME bytes.
size_t proto_encode(uint8_t type, const uint8_t *payload, size_t len, uint8_t *frame);
