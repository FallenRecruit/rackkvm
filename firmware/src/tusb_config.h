#pragma once

#define CFG_TUSB_RHPORT0_MODE OPT_MODE_DEVICE
#define CFG_TUD_ENDPOINT0_SIZE 64

#define CFG_TUD_HID 3
#define CFG_TUD_HID_EP_BUFSIZE 16
#define CFG_TUD_CDC 0
#define CFG_TUD_MSC 0
#define CFG_TUD_MIDI 0
#define CFG_TUD_VENDOR 0

// Interface numbers
#define ITF_KEYBOARD  0
#define ITF_MOUSE_ABS 1
#define ITF_MOUSE_REL 2
