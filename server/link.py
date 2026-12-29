"""One target's serial link to its Pico: heartbeat, status and reconnect."""
import threading
import time

import serial

import kvmproto as p

BAUD = 115200


class Link:
    def __init__(self, port):
        self.port = port
        self.bytes = 0  # sent and received, for the settings page
        self._serial = None
        self._lock = threading.Lock()
        self._status = None
        self._status_time = 0.0
        self._hdd_time = 0.0
        self._running = True
        threading.Thread(target=self._run, daemon=True).start()

    def send(self, frame):
        """Send a frame. Input is dropped, not queued, while the port is down."""
        with self._lock:
            if self._serial is None:
                return False
            try:
                self._serial.write(frame)
                self.bytes += len(frame)
                return True
            except (OSError, serial.SerialException):
                self._drop()
                return False

    def status(self):
        now = time.monotonic()
        if self._status is None or now - self._status_time > 1:
            return {"online": False}
        leds, usb, keyboard, version = self._status
        return {
            "online": True,
            "power": "blink" if leds & 4 else "on" if leds & 1 else "off",
            "hdd": now - self._hdd_time < 0.3,
            "usb": bool(usb & 1),
            "suspended": bool(usb & 2),
            "num": bool(keyboard & 1),
            "caps": bool(keyboard & 2),
            "scroll": bool(keyboard & 4),
            "firmware": version,
        }

    def close(self):
        self.send(p.encode(p.MSG_RELEASE_ALL))
        self._running = False
        with self._lock:
            self._drop()

    def _drop(self):
        if self._serial is not None:
            try:
                self._serial.close()
            except (OSError, serial.SerialException):
                pass
            self._serial = None

    def _run(self):
        buf = bytearray()
        last_beat = 0.0
        while self._running:
            port = self._serial
            if port is None:
                try:
                    opened = serial.serial_for_url(self.port, BAUD, timeout=0.05,
                                                   write_timeout=0.1)
                    with self._lock:
                        if not self._running:  # closed while opening
                            opened.close()
                            return
                        self._serial = opened
                    buf.clear()
                except (OSError, serial.SerialException):
                    time.sleep(1)
                continue
            if time.monotonic() - last_beat >= 0.1:
                self.send(p.encode(p.MSG_HEARTBEAT))
                last_beat = time.monotonic()
            try:
                data = port.read(port.in_waiting or 1)
                self.bytes += len(data)
                buf += data
            except (OSError, TypeError, serial.SerialException):
                with self._lock:
                    self._drop()
                continue
            while 0 in buf:
                frame, _, rest = buf.partition(b"\x00")
                buf = bytearray(rest)
                self._handle(p.decode(bytes(frame)))
            if len(buf) > 256:
                buf.clear()

    def _handle(self, message):
        if message and message[0] == p.MSG_STATUS and len(message[1]) == 4:
            self._status, self._status_time = message[1], time.monotonic()
            if message[1][0] & 2:
                self._hdd_time = self._status_time
