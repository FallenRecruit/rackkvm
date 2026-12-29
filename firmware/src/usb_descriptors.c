// Composite device: boot keyboard, absolute mouse, boot (relative) mouse.
#include <string.h>

#include "pico/unique_id.h"
#include "tusb.h"

static const tusb_desc_device_t device_desc = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = 0x1209,   // pid.codes
    .idProduct = 0x0001,  // test PID, for private use only
    .bcdDevice = 0x0100,
    .iManufacturer = 1,
    .iProduct = 2,
    .iSerialNumber = 3,
    .bNumConfigurations = 1,
};

uint8_t const *tud_descriptor_device_cb(void) {
    return (uint8_t const *)&device_desc;
}

static const uint8_t keyboard_report[] = { TUD_HID_REPORT_DESC_KEYBOARD() };
static const uint8_t mouse_rel_report[] = { TUD_HID_REPORT_DESC_MOUSE() };

// buttons(1), x(2), y(2), wheel(1)
static const uint8_t mouse_abs_report[] = {
    0x05, 0x01, 0x09, 0x02, 0xA1, 0x01,  // Generic Desktop, Mouse, Application
    0x09, 0x01, 0xA1, 0x00,              //   Pointer, Physical
    0x05, 0x09, 0x19, 0x01, 0x29, 0x05,  //     Buttons 1-5
    0x15, 0x00, 0x25, 0x01, 0x95, 0x05, 0x75, 0x01, 0x81, 0x02,
    0x95, 0x01, 0x75, 0x03, 0x81, 0x03,  //     padding
    0x05, 0x01, 0x09, 0x30, 0x09, 0x31,  //     X, Y
    0x16, 0x00, 0x00, 0x26, 0xFF, 0x7F,  //     0..32767
    0x75, 0x10, 0x95, 0x02, 0x81, 0x02,  //     absolute
    0x09, 0x38, 0x15, 0x81, 0x25, 0x7F,  //     Wheel -127..127
    0x75, 0x08, 0x95, 0x01, 0x81, 0x06,  //     relative
    0xC0, 0xC0,
};

uint8_t const *tud_hid_descriptor_report_cb(uint8_t instance) {
    switch (instance) {
        case ITF_KEYBOARD: return keyboard_report;
        case ITF_MOUSE_ABS: return mouse_abs_report;
        default: return mouse_rel_report;
    }
}

#define CONFIG_LEN (TUD_CONFIG_DESC_LEN + 3 * TUD_HID_DESC_LEN)

static const uint8_t config_desc[] = {
    TUD_CONFIG_DESCRIPTOR(1, 3, 0, CONFIG_LEN, TUSB_DESC_CONFIG_ATT_REMOTE_WAKEUP, 100),
    TUD_HID_DESCRIPTOR(ITF_KEYBOARD, 0, HID_ITF_PROTOCOL_KEYBOARD,
                       sizeof(keyboard_report), 0x81, CFG_TUD_HID_EP_BUFSIZE, 1),
    TUD_HID_DESCRIPTOR(ITF_MOUSE_ABS, 0, HID_ITF_PROTOCOL_NONE,
                       sizeof(mouse_abs_report), 0x82, CFG_TUD_HID_EP_BUFSIZE, 1),
    TUD_HID_DESCRIPTOR(ITF_MOUSE_REL, 0, HID_ITF_PROTOCOL_MOUSE,
                       sizeof(mouse_rel_report), 0x83, CFG_TUD_HID_EP_BUFSIZE, 1),
};

uint8_t const *tud_descriptor_configuration_cb(uint8_t index) {
    (void)index;
    return config_desc;
}

uint16_t const *tud_descriptor_string_cb(uint8_t index, uint16_t langid) {
    (void)langid;
    static uint16_t desc[33];
    char serial[2 * PICO_UNIQUE_BOARD_ID_SIZE_BYTES + 1];
    const char *str;
    size_t len;

    if (index == 0) {
        desc[1] = 0x0409;  // English (US)
        len = 1;
    } else {
        if (index == 1) str = "MultiKVM";
        else if (index == 2) str = "MultiKVM HID";
        else if (index == 3) {
            pico_get_unique_board_id_string(serial, sizeof(serial));
            str = serial;
        } else return NULL;

        len = strlen(str);
        if (len > 32) len = 32;
        for (size_t i = 0; i < len; ++i) desc[1 + i] = str[i];
    }
    desc[0] = (uint16_t)((TUSB_DESC_STRING << 8) | (2 * len + 2));
    return desc;
}
