"""Runs one uStreamer per watched target and stops it when nobody is looking."""
import asyncio
import os

import aiohttp

IDLE_STOP_SECONDS = 5


class Video:
    def __init__(self, target, run_dir, binary="ustreamer"):
        self.source = target["video"]
        self.resolution = target.get("resolution", "1920x1080")
        self.fps = target.get("fps", 60)
        self.socket = os.path.join(run_dir, target["id"] + ".sock")
        self.binary = binary
        self.viewers = 0
        self.process = None
        self.closed = False
        self._stop_task = None
        self._lock = asyncio.Lock()

    @property
    def external(self):
        """An already running stream given as a URL instead of a capture device."""
        return self.source.startswith(("http://", "https://"))

    def command(self):
        return [
            self.binary,
            "--device", self.source,
            "--resolution", self.resolution,
            "--desired-fps", str(self.fps),
            "--format", "MJPEG",
            "--encoder", "HW",       # pass the capture chip's JPEGs through
            "--persistent",
            "--drop-same-frames", "30",
            "--unix", self.socket,
            "--unix-rm",
            "--unix-mode", "600",
        ]

    async def acquire(self):
        """Register a viewer. Return (connector, base URL) for the stream."""
        async with self._lock:
            if self.closed:
                raise RuntimeError("this computer's settings changed")
            if self._stop_task:
                self._stop_task.cancel()
                self._stop_task = None
            if self.external:
                self.viewers += 1
                return aiohttp.TCPConnector(), self.source.rstrip("/")
            if self.process is None or self.process.returncode is not None:
                if os.path.exists(self.socket):
                    os.unlink(self.socket)
                self.process = await asyncio.create_subprocess_exec(*self.command())
                for _ in range(100):
                    if os.path.exists(self.socket):
                        break
                    if self.process.returncode is not None:
                        raise RuntimeError("uStreamer exited; see the service log")
                    await asyncio.sleep(0.05)
                else:
                    await self._stop()
                    raise RuntimeError("uStreamer did not start")
            self.viewers += 1
            return aiohttp.UnixConnector(self.socket), "http://localhost"

    def release(self):
        self.viewers -= 1
        if self.viewers == 0 and not self.external:
            self._stop_task = asyncio.create_task(self._stop_when_idle())

    async def _stop_when_idle(self):
        await asyncio.sleep(IDLE_STOP_SECONDS)
        async with self._lock:
            if self.viewers == 0:
                await self._stop()

    async def _stop(self):
        process, self.process = self.process, None
        if process and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 3)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()

    async def close(self):
        async with self._lock:
            self.closed = True
            if self._stop_task:
                self._stop_task.cancel()
            await self._stop()
