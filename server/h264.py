"""H.264 for viewers who want less network traffic, encoded by Intel Quick Sync.

uStreamer keeps passing the capture chip's JPEGs through. For each H.264 viewer
they are also piped into ffmpeg, which encodes them on the GPU through VA-API.
FLV is used between ffmpeg and us because every frame in it starts with its
length, so a frame can be sent on as soon as it is complete.
"""
import asyncio
import time

CONFIG, KEY, DELTA = 0, 1, 2  # first byte of each message to the browser


def constant_quality(qp):
    return ["-rc_mode", "CQP", "-qp", str(qp)]


def target_rate(mbit):
    """Aim for this much network while the picture is moving."""
    kbit = round(mbit * 1000)
    # A small buffer, so a big change cannot queue up and add delay.
    return ["-rc_mode", "VBR", "-b:v", f"{kbit}k", "-maxrate", f"{kbit}k",
            "-bufsize", f"{kbit // 4}k"]


def command(ffmpeg, device, fps, rate):
    return [
        *ffmpeg, "-hide_banner", "-loglevel", "error",
        "-init_hw_device", f"vaapi=gpu:{device}", "-filter_hw_device", "gpu",
        "-hwaccel", "vaapi", "-hwaccel_device", "gpu", "-hwaccel_output_format", "vaapi",
        "-fflags", "nobuffer", "-flags", "low_delay", "-probesize", "32",
        "-analyzeduration", "0",
        # The capture rate, which the encoder needs to share out a target.
        "-r", str(fps),
        "-f", "mpjpeg", "-i", "pipe:0", "-an",
        # Frames the GPU could not decode are uploaded; the capture chip's 4:2:2
        # is converted to the 4:2:0 that H.264 players expect.
        "-vf", "format=nv12|vaapi,hwupload,scale_vaapi=format=nv12",
        "-fps_mode", "passthrough", "-c:v", "h264_vaapi",
        "-bf", "0", "-g", "60", "-async_depth", "1",  # nothing held back
        *rate,
        "-f", "flv", "-flush_packets", "1", "pipe:1",
    ]


async def jpegs(reader):
    """The pictures in uStreamer's multipart stream (without advance_headers)."""
    try:
        while True:
            size = None
            while (line := await reader.readline()) != b"\r\n":
                if not line:
                    return
                name, _, value = line.partition(b":")
                if name.lower() == b"content-length":
                    size = int(value)
            if size is not None:  # else the blank line after a picture
                yield await reader.readexactly(size)
    except asyncio.IncompleteReadError:
        pass


class Unchanged:
    """Says which frames to send, holding back repeats of a still screen."""

    def __init__(self, seconds, clock=time.monotonic):
        self.seconds, self.clock = seconds, clock
        self.last, self.sent, self.repeats = None, 0, 0

    def __call__(self, frame):
        self.repeats = self.repeats + 1 if frame == self.last else 0
        # Two repeats go through, in case a decoder is holding the change back.
        if self.repeats > 2 and self.clock() - self.sent < self.seconds:
            return False
        self.last, self.sent = frame, self.clock()
        return True


async def limit_rate(reader, writer, fps, count, keep=None):
    """Copy uStreamer's MJPEG to ffmpeg at no more than fps frames a second.

    Always the newest frame, and the last one before a still screen is never
    lost. count() is told the size of every frame read, sent on or not, and
    keep(frame) may turn one down.
    """
    latest, arrived = None, asyncio.Event()

    async def read():
        nonlocal latest
        try:
            async for latest in jpegs(reader):
                count(len(latest))
                arrived.set()
        finally:
            latest_done.set()
            arrived.set()

    latest_done = asyncio.Event()
    reading = asyncio.create_task(read())
    clock, due = asyncio.get_running_loop().time, 0
    try:
        while True:
            await arrived.wait()
            await asyncio.sleep(max(0, due - clock()))
            arrived.clear()
            frame, latest = latest, None
            if frame is not None and (keep is None or keep(frame)):
                writer.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
                             % len(frame) + frame + b"\r\n")
                await writer.drain()
                due = max(due + 1 / fps, clock())
            if latest_done.is_set() and latest is None:
                return
    finally:
        reading.cancel()


async def frames(reader):
    """Read ffmpeg's FLV output as messages for the browser, until it ends."""
    try:
        await reader.readexactly(13)  # file header and the first length field
        while True:
            header = await reader.readexactly(11)
            data = await reader.readexactly(int.from_bytes(header[1:4], "big"))
            await reader.readexactly(4)
            # A video tag holding H.264. Byte 1: 0 is the setup record, 1 a frame.
            if header[0] != 9 or len(data) < 5 or data[0] & 0x0F != 7 or data[1] > 1:
                continue
            kind = CONFIG if data[1] == 0 else KEY if data[0] >> 4 == 1 else DELTA
            yield bytes([kind]) + data[5:]
    except asyncio.IncompleteReadError:
        return
