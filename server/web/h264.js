"use strict";

// Plays the H.264 stream onto a canvas with the browser's own decoder.
// Returns a function that stops it. onFail is called if it ends by itself.
function playH264(id, canvas, onFail) {
  const context = canvas.getContext("2d");
  const socket = new WebSocket(
    `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/${id}/h264`);
  socket.binaryType = "arraybuffer";
  let decoder = null, count = 0, stopped = false, shown = false;

  function stop() {
    stopped = true;
    socket.close();
    if (decoder && decoder.state !== "closed") decoder.close();
  }
  function fail() {
    if (stopped) return;
    stop();
    onFail(shown);
  }

  socket.onmessage = ({ data }) => {
    const kind = new Uint8Array(data, 0, 1)[0];
    const payload = new Uint8Array(data, 1);
    try {
      if (kind === 0) {  // setup record: which H.264 this is
        const codec = [...payload.slice(1, 4)].map((b) => b.toString(16).padStart(2, "0")).join("");
        decoder = new VideoDecoder({
          output: (frame) => {
            if (canvas.width !== frame.displayWidth || canvas.height !== frame.displayHeight) {
              canvas.width = frame.displayWidth;
              canvas.height = frame.displayHeight;
            }
            context.drawImage(frame, 0, 0);
            frame.close();
            shown = true;
          },
          error: fail,
        });
        decoder.configure({ codec: `avc1.${codec}`, description: payload,
                            optimizeForLatency: true });
      } else if (decoder?.state === "configured") {
        decoder.decode(new EncodedVideoChunk({
          type: kind === 1 ? "key" : "delta", timestamp: count++, data: payload }));
      }
    } catch {
      fail();
    }
  };
  socket.onclose = fail;
  return stop;
}
