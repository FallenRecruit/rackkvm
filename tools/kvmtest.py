#!/usr/bin/env python3
"""Drive one target's Pico over the CP2102 from a prompt. Needs pyserial.

    python3 kvmtest.py /dev/ttyUSB0      (Windows: python kvmtest.py COM5)
"""
import argparse
import string
import threading
import time

import serial

import kvmproto as p

BAUD = 115200

MODIFIERS = {"ctrl": 0x01, "shift": 0x02, "alt": 0x04, "win": 0x08, "altgr": 0x40}

KEYS = {c: 0x04 + i for i, c in enumerate(string.ascii_lowercase)}
KEYS.update({c: 0x1E + i for i, c in enumerate("1234567890")})
KEYS.update({"enter": 0x28, "esc": 0x29, "backspace": 0x2A, "tab": 0x2B,
             "space": 0x2C, "capslock": 0x39, "insert": 0x49, "home": 0x4A,
             "pageup": 0x4B, "delete": 0x4C, "end": 0x4D, "pagedown": 0x4E,
             "right": 0x4F, "left": 0x50, "down": 0x51, "up": 0x52})
KEYS.update({f"f{n}": 0x39 + n for n in range(1, 13)})

# US layout: character -> (modifiers, key code)
CHARS = {c: (0, KEYS[c]) for c in string.ascii_lowercase + string.digits}
CHARS.update({c.upper(): (0x02, KEYS[c]) for c in string.ascii_lowercase})
CHARS.update({" ": (0, 0x2C), "\t": (0, 0x2B)})
for plain, shifted, code in [("-", "_", 0x2D), ("=", "+", 0x2E), ("[", "{", 0x2F),
                             ("]", "}", 0x30), ("\\", "|", 0x31), (";", ":", 0x33),
                             ("'", '"', 0x34), ("`", "~", 0x35), (",", "<", 0x36),
                             (".", ">", 0x37), ("/", "?", 0x38)]:
    CHARS[plain] = (0, code)
    CHARS[shifted] = (0x02, code)
CHARS.update({c: (0x02, KEYS[d]) for c, d in zip("!@#$%^&*()", "1234567890")})

HELP = """\
type TEXT              type TEXT (US layout)
key COMBO              e.g. key enter, key ctrl+alt+delete, key win+r
move X Y               absolute pointer, 0.0 to 1.0
click [left|right|middle]
rel DX DY              relative movement, -127 to 127
wheel N                scroll, -127 to 127
power | reset          short press (asks first)
forceoff               hold power for 5 s (asks first)
status                 last report from the Pico
quit"""


class Link:
    def __init__(self, port):
        self.serial = serial.Serial(port, BAUD, timeout=0.05)
        self.lock = threading.Lock()
        self.status = None
        self.status_time = 0.0
        self.running = True
        for target in (self._heartbeat, self._reader):
            threading.Thread(target=target, daemon=True).start()

    def send(self, frame):
        with self.lock:
            self.serial.write(frame)

    def _heartbeat(self):
        while self.running:
            self.send(p.encode(p.MSG_HEARTBEAT))
            time.sleep(0.1)

    def _reader(self):
        buf = bytearray()
        while self.running:
            buf += self.serial.read(64)
            while 0 in buf:
                frame, _, rest = buf.partition(b"\x00")
                buf = bytearray(rest)
                msg = p.decode(bytes(frame))
                if msg and msg[0] == p.MSG_STATUS and len(msg[1]) == 4:
                    self.status, self.status_time = msg[1], time.monotonic()

    def close(self):
        self.send(p.encode(p.MSG_RELEASE_ALL))
        self.running = False
        time.sleep(0.15)
        self.serial.close()


def tap(link, modifiers, code):
    link.send(p.keyboard(modifiers, [code] if code else []))
    time.sleep(0.02)
    link.send(p.keyboard())
    time.sleep(0.02)


def show_status(link):
    if not link.status or time.monotonic() - link.status_time > 1:
        print("no status from the Pico (check TX/RX, ground and power)")
        return
    leds, usb, kbd, version = link.status
    power = "blinking" if leds & 4 else "on" if leds & 1 else "off"
    print(f"firmware {version} | power LED {power} | HDD {'active' if leds & 2 else 'idle'}"
          f" | USB {'connected' if usb & 1 else 'not connected'}"
          f"{' (suspended)' if usb & 2 else ''}"
          f" | caps lock {'on' if kbd & 2 else 'off'}")


def run(link, line, position):
    command, _, rest = line.partition(" ")
    args = rest.split()
    if command == "type":
        for char in rest:
            if char in CHARS:
                tap(link, *CHARS[char])
            else:
                print(f"skipped {char!r}")
    elif command == "key":
        modifiers, code = 0, 0
        for name in rest.lower().split("+"):
            if name in MODIFIERS:
                modifiers |= MODIFIERS[name]
            else:
                code = KEYS[name]
        tap(link, modifiers, code)
    elif command == "move":
        position[:] = float(args[0]), float(args[1])
        link.send(p.mouse_abs(*position))
    elif command == "click":
        button = {"left": 1, "right": 2, "middle": 4}[args[0] if args else "left"]
        # Relative report with no movement, so the pointer stays where it is.
        link.send(p.mouse_rel(0, 0, button))
        time.sleep(0.05)
        link.send(p.mouse_rel(0, 0))
    elif command == "rel":
        link.send(p.mouse_rel(int(args[0]), int(args[1])))
    elif command == "wheel":
        link.send(p.mouse_rel(0, 0, wheel=int(args[0])))
    elif command in ("power", "reset", "forceoff"):
        if input(f"really {command} the target? [y/N] ").lower() == "y":
            link.send(p.switch(1 if command == "reset" else 0,
                               5000 if command == "forceoff" else 200))
    elif command == "status":
        show_status(link)
    else:
        print(HELP)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("port")
    link = Link(parser.parse_args().port)
    position = [0.5, 0.5]
    print(HELP)
    try:
        while True:
            line = input("kvm> ").strip()
            if line == "quit":
                break
            if not line:
                continue
            try:
                run(link, line, position)
            except (KeyError, ValueError, IndexError) as error:
                print(f"bad command: {error}")
    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        link.close()


if __name__ == "__main__":
    main()
