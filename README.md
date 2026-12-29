# MultiKVM

A KVM over IP for several computers: one x86 box, one web page. Each target computer has two
cables back to the box, HDMI for video and a 4-wire control cable for keyboard, mouse, power,
reset and front panel lights.

- **[Installation](docs/INSTALL.md):** parts, wiring, Pico firmware and the KVM box.
- **[Usage](docs/USAGE.md):** the web page on a computer and on a phone.
- [Design](DESIGN.md): why it is built this way.

| Folder | Contents |
|---|---|
| `firmware/` | Raspberry Pi Pico firmware (C) |
| `server/` | Web server (Python) and web page |
| `os/` | Debian install script, service and example config |
| `tools/` | Serial test script and Windows firmware build script |

**Status:** the software has been tested on a development PC with a fake Pico and fake video.
The wiring and the behaviour with real capture cards and targets still need proving.
