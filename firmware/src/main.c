// MultiKVM Pico firmware: USB keyboard and mouse plus front panel control,
// driven by the KVM box over UART.
#include <string.h>

#include "hardware/uart.h"
#include "hardware/watchdog.h"
#include "pico/stdlib.h"
#include "tusb.h"

#include "proto.h"

#define FW_VERSION 1

// Same UART pins as PiKVM's pico-hid, so existing wiring carries over.
#define KVM_UART     uart1
#define PIN_UART_TX  20
#define PIN_UART_RX  21
#define UART_BAUD    115200

#define PIN_SW_POWER  14  // high = press (drives a PC817)
#define PIN_SW_RESET  15
#define PIN_LED_POWER 16  // low = lit (PC817 transistor to GND)
#define PIN_LED_HDD   17

#define HEARTBEAT_TIMEOUT_MS 500
#define STATUS_PERIOD_MS     100
#define SWITCH_MAX_MS        10000
#define BLINK_WINDOW_MS      4000

// ---------------------------------------------------------------- HID queues

#define QUEUE_LEN 32
#define REPORT_MAX 8

typedef struct {
    uint8_t data[QUEUE_LEN][REPORT_MAX];
    uint8_t head, count, size;
} queue_t_;

static queue_t_ queues[CFG_TUD_HID] = {
    [ITF_KEYBOARD] = { .size = 8 },   // mods, reserved, 6 keys
    [ITF_MOUSE_ABS] = { .size = 6 },  // buttons, x, y, wheel
    [ITF_MOUSE_REL] = { .size = 5 },  // buttons, dx, dy, wheel, pan
};

static uint8_t *queue_tail(queue_t_ *q) {
    return q->count ? q->data[(q->head + q->count - 1) % QUEUE_LEN] : NULL;
}

// When full, the newest entry is overwritten so the final state is still right.
static void queue_push(queue_t_ *q, const uint8_t *report) {
    if (q->count < QUEUE_LEN) ++q->count;
    memcpy(queue_tail(q), report, q->size);
}

static void queues_clear(void) {
    for (int i = 0; i < CFG_TUD_HID; ++i) queues[i].count = 0;
}

static void queues_send(void) {
    for (uint8_t i = 0; i < CFG_TUD_HID; ++i) {
        queue_t_ *q = &queues[i];
        if (!q->count || !tud_hid_n_ready(i)) continue;
        if (tud_hid_n_report(i, 0, q->data[q->head], q->size)) {
            q->head = (q->head + 1) % QUEUE_LEN;
            --q->count;
        }
    }
}

// ----------------------------------------------------------------- HID state

static uint8_t abs_buttons, rel_buttons, abs_pos[4];
static bool keys_held;

static void send_keyboard(const uint8_t *p) {  // modifiers, 6 keys
    uint8_t r[8] = { p[0], 0 };
    memcpy(r + 2, p + 1, 6);
    keys_held = false;
    for (int i = 0; i < 7; ++i) keys_held |= p[i] != 0;
    queue_push(&queues[ITF_KEYBOARD], r);
}

static void send_mouse_abs(const uint8_t *p) {  // buttons, x, y, wheel
    queue_t_ *q = &queues[ITF_MOUSE_ABS];
    uint8_t *tail = queue_tail(q);
    abs_buttons = p[0];
    memcpy(abs_pos, p + 1, sizeof(abs_pos));
    // Replace a pending plain movement with the newer position.
    if (tail && tail[0] == p[0] && tail[5] == 0 && p[5] == 0) memcpy(tail, p, 6);
    else queue_push(q, p);
}

static void send_mouse_rel(const uint8_t *p) {  // buttons, dx, dy, wheel
    uint8_t r[5] = { p[0], p[1], p[2], p[3], 0 };
    rel_buttons = p[0];
    queue_push(&queues[ITF_MOUSE_REL], r);
}

static void release_all(void) {
    static const uint8_t none[7] = { 0 };
    if (keys_held) send_keyboard(none);
    if (abs_buttons) {
        uint8_t r[6] = { 0 };
        memcpy(r + 1, abs_pos, sizeof(abs_pos));
        send_mouse_abs(r);
    }
    if (rel_buttons) send_mouse_rel(none);
}

uint16_t tud_hid_get_report_cb(uint8_t instance, uint8_t id, hid_report_type_t type,
                               uint8_t *buffer, uint16_t len) {
    (void)instance; (void)id; (void)type; (void)buffer; (void)len;
    return 0;
}

static uint8_t keyboard_leds;  // num, caps, scroll lock as set by the target

void tud_hid_set_report_cb(uint8_t instance, uint8_t id, hid_report_type_t type,
                           uint8_t const *buffer, uint16_t len) {
    (void)id;
    if (instance == ITF_KEYBOARD && type == HID_REPORT_TYPE_OUTPUT && len >= 1) {
        keyboard_leds = buffer[0];
    }
}

// --------------------------------------------------------------- Front panel

static const uint switch_pins[2] = { PIN_SW_POWER, PIN_SW_RESET };
static uint32_t switch_release_at[2];  // 0 = not pressed

static void switch_press(uint8_t which, uint16_t ms, uint32_t now) {
    if (which > 1 || ms == 0) return;
    if (ms > SWITCH_MAX_MS) ms = SWITCH_MAX_MS;
    gpio_put(switch_pins[which], 1);
    switch_release_at[which] = (now + ms) | 1;
}

static void switches_update(uint32_t now) {
    for (int i = 0; i < 2; ++i) {
        if (switch_release_at[i] && (int32_t)(now - switch_release_at[i]) >= 0) {
            gpio_put(switch_pins[i], 0);
            switch_release_at[i] = 0;
        }
    }
}

static bool hdd_seen;                 // latched until the next status frame
static uint32_t power_edges[3];       // times of the latest power LED changes
static unsigned power_edge_count;

static void leds_sample(uint32_t now) {
    static bool raw_last, stable;
    static uint32_t changed_at;

    if (!gpio_get(PIN_LED_HDD)) hdd_seen = true;

    bool raw = !gpio_get(PIN_LED_POWER);
    if (raw != raw_last) {
        raw_last = raw;
        changed_at = now;
    } else if (raw != stable && now - changed_at >= 20) {
        stable = raw;
        power_edges[power_edge_count++ % 3] = now;
    }
}

static uint8_t leds_status(uint32_t now) {
    bool lit = !gpio_get(PIN_LED_POWER);
    // Three changes inside the window means blinking (usually sleep).
    bool blinking = power_edge_count >= 3 &&
                    now - power_edges[power_edge_count % 3] < BLINK_WINDOW_MS;
    uint8_t bits = (lit ? 1 : 0) | (hdd_seen ? 2 : 0) | (blinking ? 4 : 0);
    hdd_seen = false;
    return bits;
}

// -------------------------------------------------------------------- Serial

static void handle_message(const uint8_t *m, size_t len, uint32_t now) {
    const uint8_t *p = m + 1;
    size_t plen = len - 1;
    bool mounted = tud_mounted();

    if (mounted && tud_suspended() &&
        (m[0] == MSG_KEYBOARD || m[0] == MSG_MOUSE_ABS || m[0] == MSG_MOUSE_REL)) {
        tud_remote_wakeup();
    }

    switch (m[0]) {
        case MSG_KEYBOARD:  if (mounted && plen == 7) send_keyboard(p); break;
        case MSG_MOUSE_ABS: if (mounted && plen == 6) send_mouse_abs(p); break;
        case MSG_MOUSE_REL: if (mounted && plen == 4) send_mouse_rel(p); break;
        case MSG_SWITCH:
            if (plen == 3) switch_press(p[0], (uint16_t)(p[1] | (p[2] << 8)), now);
            break;
        case MSG_RELEASE_ALL: release_all(); break;
        default: break;
    }
}

static void send_status(uint32_t now) {
    uint8_t payload[4] = {
        leds_status(now),
        (uint8_t)((tud_mounted() ? 1 : 0) | (tud_suspended() ? 2 : 0)),
        keyboard_leds,
        FW_VERSION,
    };
    uint8_t frame[PROTO_MAX_FRAME];
    size_t n = proto_encode(MSG_STATUS, payload, sizeof(payload), frame);
    uart_write_blocking(KVM_UART, frame, n);  // fits in the 32 byte TX FIFO
}

int main(void) {
    // Switch outputs first, so they are never left floating.
    for (int i = 0; i < 2; ++i) {
        gpio_init(switch_pins[i]);
        gpio_put(switch_pins[i], 0);
        gpio_set_dir(switch_pins[i], GPIO_OUT);
    }
    const uint led_pins[2] = { PIN_LED_POWER, PIN_LED_HDD };
    for (int i = 0; i < 2; ++i) {
        gpio_init(led_pins[i]);
        gpio_pull_up(led_pins[i]);
    }

    uart_init(KVM_UART, UART_BAUD);
    gpio_set_function(PIN_UART_TX, GPIO_FUNC_UART);
    gpio_set_function(PIN_UART_RX, GPIO_FUNC_UART);
    gpio_pull_up(PIN_UART_RX);  // quiet line when the cable is unplugged

    tusb_init();
    watchdog_enable(1000, true);

    proto_rx_t rx = { 0 };
    uint32_t last_rx = 0, last_status = 0;

    while (true) {
        uint32_t now = to_ms_since_boot(get_absolute_time());
        watchdog_update();
        tud_task();

        while (uart_is_readable(KVM_UART)) {
            uint8_t msg[PROTO_MAX_DECODED];
            size_t n = proto_rx_byte(&rx, (uint8_t)uart_getc(KVM_UART), msg);
            if (n) {
                last_rx = now;
                handle_message(msg, n, now);
            }
        }

        // Nothing may stay held if the KVM box goes quiet.
        if (now - last_rx > HEARTBEAT_TIMEOUT_MS) release_all();

        if (tud_mounted()) queues_send();
        else queues_clear();

        switches_update(now);
        leds_sample(now);

        if (now - last_status >= STATUS_PERIOD_MS) {
            last_status = now;
            send_status(now);
        }
    }
}
