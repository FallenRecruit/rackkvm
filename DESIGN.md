# MultiKVM design (draft 1)

One x86 box, one web page, several target machines. Each target has two cables back to the KVM: HDMI (video) and a 4-wire control cable.

```
Target machine                                   KVM box (N150, Linux)
--------------                                   ---------------------
HDMI out ────────────── HDMI cable ────────────> MS2130 ──USB 3──┐
                                                                 ├─ kvmd ── web UI (LAN)
motherboard USB <── Pico <── 5V GND TX RX ─────> CP2102 ──USB 2──┘
front panel header <──┘ (optocouplers)
```

The Pico, optocouplers and wiring to the motherboard live inside the target's case.

## Hardware

### Per target

| Part | Notes |
|---|---|
| MS2130 capture | Use a USB 3 port. |
| CP2102 module | 3.3 V logic, with a 5 V pin broken out. |
| Raspberry Pi Pico (or Pico 2) | USB keyboard and mouse, front panel control. |
| 4 x PC817 optocoupler | Power switch, reset switch, power LED, HDD LED. |
| 1N5817 (or similar Schottky) | Feeds KVM 5 V into the Pico's VSYS. |
| Resistors | 2 x 330 Ω (switch drive), 2 x 1 kΩ (LED sense). |
| 4+ core cable and keyed connector | Cat5e works. If you use RJ45 jacks, label them clearly: they are not Ethernet. |

### Control cable

| CP2102 (KVM end) | Pico (target end) |
|---|---|
| 5V | VSYS (pin 39), through the Schottky |
| GND | GND |
| TXD | GP21 / UART1 RX (pin 27) |
| RXD | GP20 / UART1 TX (pin 26) |

- **Why 5 V goes down the cable:** many machines cut USB power when off. A Pico powered only by the target could then not press the power button.
- The link runs at 115200 baud (same pins and speed as pico-hid). Keep the cable around 2-3 m. For longer runs, add RS-485 transceivers.
- With twisted pair, pair each of TX, RX and 5V with a ground wire.

### Front panel

- **Switches (GP14 power, GP15 reset):** GPIO → 330 Ω → PC817 LED → GND. The PC817 transistor goes across the header pins, in parallel with the case button (collector to the higher-voltage pin).
- **LEDs (GP16 power, GP17 HDD):** header LED+ → 1 kΩ → PC817 LED → header LED-, in parallel with the case LED. The transistor pulls the GPIO to GND, using the Pico's internal pull-up, so low means lit. Check with a meter or by eye that the case LED still behaves.
- The optocouplers keep the motherboard header isolated from the Pico.

### KVM box

- Each target uses one USB 3 port (capture) and one USB 2 port (CP2102). Check the N150 board's port count; use a powered hub for extras.
- 1080p60 uncompressed (YUYV) is about 249 MB/s per stream, so only capture the machine being viewed, and prefer MJPEG.
- Cheap CP2102 and MS2130 units often share serial numbers. Identify them by physical port (`/dev/serial/by-path/`, `/dev/v4l/by-path/`) and keep each target's cables in fixed ports.

## Software

### OS

Debian stable, minimal install, no desktop. Alpine is smaller, but Debian makes drivers (including Intel video acceleration) and packages easier. The idle overhead difference is negligible on an N150.

### Video

1. **Start with MJPEG passthrough using uStreamer.** The capture chip does the compression, the N150 only copies bytes, and nothing queues in an encoder. Expect roughly 100-200 Mbit/s at 1080p60, fine on wired gigabit.
2. **Add H.264 over WebRTC later only if needed** (Wi-Fi, VPN). It needs a transcode on the N150's iGPU (VAAPI), which adds moving parts and possibly latency.

Set each target to output 1080p60 so the capture chip does no scaling.

### Server (`kvmd`)

One Python service (aiohttp and pyserial from Debian, so nothing to compile; uStreamer does the heavy lifting):
- serves the web page and login
- maps each target to its video and serial device from a config file
- starts uStreamer for the selected target and stops it when nobody is watching
- takes keyboard, mouse and power events over a WebSocket and writes them to the right serial port
- reports LED states back to the page

### Web UI

- Target list with power and HDD indicators.
- Video view with keyboard and mouse capture, fullscreen, and buttons for Ctrl+Alt+Del and other keys the browser intercepts.
- Power and reset with a confirmation, plus "hold power 5 s" to force off.
- HTTPS (self-signed is fine). Browsers only allow full keyboard lock in a secure, fullscreen page, and not every browser supports it.

### Pico firmware

C with the Pico SDK and TinyUSB.

- USB devices: boot-protocol keyboard (works in BIOS), absolute mouse (pointer follows the browser cursor), relative mouse (fallback for BIOS and games).
- Release every key and button if the KVM's heartbeat stops for 500 ms, so nothing sticks.
- Stretch short HDD LED pulses so the UI can see them. Report a blinking power LED as sleep.
- Time-limit switch presses in firmware, so a crashed server cannot hold the power button down.

### Serial protocol

Binary frames, COBS encoded, `0x00` delimited: `type | payload | crc16`.

| Direction | Type | Payload |
|---|---|---|
| to Pico | keyboard | modifiers, 6 key codes |
| to Pico | mouse absolute | buttons, x, y, wheel |
| to Pico | mouse relative | buttons, dx, dy, wheel |
| to Pico | switch press | which, duration |
| to Pico | heartbeat | none |
| to KVM | status | LED bits, USB connected, firmware version |

## Security

The web page is full physical access to every target. Require a login, never port-forward it, and use WireGuard or Tailscale if you ever need it remotely.

## Build order

1. **Pico firmware and a Python test script:** typing and mouse movement on one target over the CP2102.
2. **Front panel circuit:** test on a breadboard before connecting a motherboard.
3. **`kvmd` with one target:** uStreamer video plus input in the browser.
4. **Multiple targets:** config file, switching, status.
5. **Measure latency**, then decide whether H.264 is worth it. Film a millisecond timer on the target and in the browser side by side.
