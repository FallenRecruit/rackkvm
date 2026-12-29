"""H.264 for viewers who want less network traffic, encoded by Intel Quick Sync.

uStreamer keeps passing the capture chip's JPEGs through. For each H.264 viewer
they are also piped into ffmpeg, which encodes them on the GPU through VA-API.
FLV is used between ffmpeg and us because every frame in it starts with its
length, so a frame can be sent on as soon as it is complete.
"""
import asyncio
import io
import time

try:
    from PIL import Image, ImageChops
except ImportError:
    Image = None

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


# How far one point of the shrunken picture (an 8x8 block of the screen, averaged)
# may move, out of 255, and still count as capture noise. A blinking text cursor
# moves it by dozens.
NOISE = 8


def shrink(frame):
    """An eighth-size copy, which averages most noise away and is cheap to decode."""
    picture = Image.open(io.BytesIO(frame))
    picture.draft("RGB", (picture.width // 8, picture.height // 8))
    return picture.convert("RGB")


def difference(a, b):
    if a.size != b.size:
        return 255
    return max(high for _, high in ImageChops.difference(a, b).getextrema())


class Unchanged:
    """Says which frames to send, holding back repeats of a still screen."""

    def __init__(self, seconds, clock=time.monotonic):
        self.seconds, self.clock = seconds, clock
        self.last, self.picture, self.sent, self.repeats = None, None, 0, 0
        self.frames, self.passed, self.noise = 0, 0, 0

    def __call__(self, frame):
        # Compared with the last frame that changed, so a slow fade still adds up.
        same, picture = frame == self.last, None
        if not same and Image:
            try:
                picture = shrink(frame)
                if self.picture is not None:
                    moved = difference(picture, self.picture)
                    same = moved <= NOISE
                    if same:
                        self.noise = max(self.noise, moved)
            except (OSError, ValueError):
                pass  # a damaged frame: send it as before
        self.frames += 1
        self.repeats = self.repeats + 1 if same else 0
        if not same:
            self.last, self.picture = frame, picture
        # Two repeats go through, in case a decoder is holding the change back.
        if self.repeats > 2 and self.clock() - self.sent < self.seconds:
            return False
        self.sent = self.clock()
        self.passed += 1
        return True

    def summary(self):
        return (f"still screen: sent {self.passed} of {self.frames} frames, "
                f"noise up to {self.noise} (allowed {NOISE})")


async def relay(reader, send, count, fps=None, keep=None):
    """Pass on the newest of uStreamer's pictures, at most fps a second.

    The last one before a still screen is never lost. count() is told the size of
    every frame read, keep(frame) may turn one down, and send(frame) returns
    False to stop.
    """
    latest, arrived, ended = None, asyncio.Event(), False

    async def read():
        nonlocal latest, ended
        try:
            async for latest in jpegs(reader):
                count(len(latest))
                arrived.set()
        finally:
            ended = True
            arrived.set()

    reading = asyncio.create_task(read())
    clock, due = asyncio.get_running_loop().time, 0
    try:
        while True:
            await arrived.wait()
            await asyncio.sleep(max(0, due - clock()))
            arrived.clear()
            frame, latest = latest, None
            # Decoding off the event loop, so it never holds up the mouse.
            if frame is not None and (keep is None or await asyncio.to_thread(keep, frame)):
                if await send(frame) is False:
                    return
                if fps:
                    due = max(due + 1 / fps, clock())
            if ended and latest is None:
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
