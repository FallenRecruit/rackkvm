"use strict";

const $ = (id) => document.getElementById(id);
const screen = $("screen"), video = $("video");

// KeyboardEvent.code -> USB HID usage
const KEYS = {};
[..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"].forEach((c, i) => KEYS["Key" + c] = 0x04 + i);
[..."1234567890"].forEach((c, i) => KEYS["Digit" + c] = 0x1e + i);
for (let n = 1; n <= 12; n++) KEYS["F" + n] = 0x39 + n;
[..."1234567890"].forEach((c, i) => KEYS["Numpad" + c] = 0x59 + i);
Object.assign(KEYS, {
  Enter: 0x28, Escape: 0x29, Backspace: 0x2a, Tab: 0x2b, Space: 0x2c, Minus: 0x2d,
  Equal: 0x2e, BracketLeft: 0x2f, BracketRight: 0x30, Backslash: 0x31, Semicolon: 0x33,
  Quote: 0x34, Backquote: 0x35, Comma: 0x36, Period: 0x37, Slash: 0x38, CapsLock: 0x39,
  PrintScreen: 0x46, ScrollLock: 0x47, Pause: 0x48, Insert: 0x49, Home: 0x4a,
  PageUp: 0x4b, Delete: 0x4c, End: 0x4d, PageDown: 0x4e, ArrowRight: 0x4f,
  ArrowLeft: 0x50, ArrowDown: 0x51, ArrowUp: 0x52, NumLock: 0x53, NumpadDivide: 0x54,
  NumpadMultiply: 0x55, NumpadSubtract: 0x56, NumpadAdd: 0x57, NumpadEnter: 0x58,
  NumpadDecimal: 0x63, IntlBackslash: 0x64, ContextMenu: 0x65,
});
const MODS = {
  ControlLeft: 1, ShiftLeft: 2, AltLeft: 4, MetaLeft: 8,
  ControlRight: 16, ShiftRight: 32, AltRight: 64, MetaRight: 128,
};
const COMBOS = { "ctrl+alt+del": [5, [0x4c]], "win": [8, []], "alt+tab": [4, [0x2b]] };

let current = null, socket = null, dropped = false;
let mods = 0, buttons = 0;
const keys = new Set();
let pointer = { x: 0.5, y: 0.5 }, moved = false, rel = { x: 0, y: 0 };

function send(message) {
  if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}
const sendKeys = () => send({ t: "keys", mods, keys: [...keys].slice(0, 6) });

function releaseAll() {
  mods = 0; buttons = 0; keys.clear();
  send({ t: "release" });
}

function connect() {
  const id = current;
  socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/${id}/ws`);
  socket.onmessage = (event) => showStatus(JSON.parse(event.data));
  socket.onopen = () => {
    // After a dropped connection the picture has stopped too, so load it again.
    if (dropped) video.src = `/api/${id}/stream?t=${Date.now()}`;
    dropped = false;
  };
  socket.onclose = () => {
    if (current !== id) return;
    $("state").textContent = "Disconnected, retrying…";
    dropped = true;
    setTimeout(() => { if (current === id) connect(); }, 1000);
  };
}

function select(id) {
  if (id === current) return;
  releaseAll();
  const old = socket;
  current = id;
  dropped = false;
  if (old) old.close();
  connect();
  video.src = `/api/${id}/stream?t=${Date.now()}`;
  for (const b of $("targets").children) b.setAttribute("aria-pressed", b.dataset.id === id);
  screen.focus();
}

function showStatus(s) {
  if (!s.online) { $("state").textContent = "No reply from the Pico"; return; }
  $("state").textContent = [
    `Power ${s.power}`, `HDD ${s.hdd ? "●" : "○"}`,
    s.usb ? (s.suspended ? "USB suspended" : "USB connected") : "USB not connected",
    s.caps ? "CAPS" : "",
  ].filter(Boolean).join(" · ");
}

async function refresh() {
  const response = await fetch("/api/targets");
  if (response.status === 401) { location.href = "/login.html"; return; }
  const list = await response.json();
  for (const b of [...$("targets").children]) {
    if (!list.some((t) => t.id === b.dataset.id)) b.remove();  // removed in settings
  }
  if (current && !list.some((t) => t.id === current)) {  // the one being viewed was removed
    current = null;
    socket?.close();
    video.removeAttribute("src");
    $("state").textContent = "Choose a target";
  }
  if (!list.length) $("state").textContent = "No computers yet. Add one in Settings.";
  for (const t of list) {
    let button = document.querySelector(`nav [data-id="${CSS.escape(t.id)}"]`);
    if (!button) {
      button = document.createElement("button");
      button.dataset.id = t.id;
      button.onclick = () => select(t.id);
      $("targets").append(button);
    }
    button.textContent = t.name;
    button.classList.toggle("on", t.power === "on");
    button.classList.toggle("blink", t.power === "blink");
  }
}

// Keyboard
screen.addEventListener("keydown", (e) => {
  const mod = MODS[e.code], key = KEYS[e.code];
  if (!mod && !key) return;
  e.preventDefault();
  if (e.repeat) return;  // the target does its own key repeat
  if (mod) mods |= mod; else keys.add(key);
  sendKeys();
});
screen.addEventListener("keyup", (e) => {
  const mod = MODS[e.code], key = KEYS[e.code];
  if (!mod && !key) return;
  e.preventDefault();
  if (mod) mods &= ~mod; else keys.delete(key);
  if (key === 0x46) {  // some browsers only report PrintScreen on release
    keys.add(key);
    sendKeys();
    keys.delete(key);
  }
  sendKeys();
});
screen.addEventListener("blur", releaseAll);
document.addEventListener("visibilitychange", () => { if (document.hidden) releaseAll(); });

// Mouse
const locked = () => document.pointerLockElement === screen;

// Position within the picture, allowing for the black bars around it.
function position(e) {
  const box = video.getBoundingClientRect();
  if (!video.naturalWidth) return null;
  const scale = Math.min(box.width / video.naturalWidth, box.height / video.naturalHeight);
  const w = video.naturalWidth * scale, h = video.naturalHeight * scale;
  const clamp = (v) => Math.min(Math.max(v, 0), 1);
  return {
    x: clamp((e.clientX - box.left - (box.width - w) / 2) / w),
    y: clamp((e.clientY - box.top - (box.height - h) / 2) / h),
  };
}

function sendMouse(wheel = 0) {
  if ($("relative").checked) {
    // Split large movements into reports of at most 127.
    do {
      const dx = Math.max(-127, Math.min(127, Math.trunc(rel.x)));
      const dy = Math.max(-127, Math.min(127, Math.trunc(rel.y)));
      rel.x -= dx; rel.y -= dy;
      send({ t: "rel", dx, dy, buttons, wheel });
      wheel = 0;
    } while (Math.abs(rel.x) >= 1 || Math.abs(rel.y) >= 1);
  } else {
    send({ t: "abs", ...pointer, buttons, wheel });
  }
  moved = false;
}

screen.addEventListener("mousemove", (e) => {
  if ($("relative").checked) {
    if (!locked()) return;
    rel.x += e.movementX; rel.y += e.movementY;
  } else {
    pointer = position(e) ?? pointer;
  }
  moved = true;
});
// At 115200 baud, movement is limited to one report every 8 ms.
setInterval(() => { if (moved) sendMouse(); }, 8);

// MouseEvent.button -> HID button bit
const BUTTONS = [1, 4, 2, 8, 16];

screen.addEventListener("mousedown", (e) => {
  e.preventDefault();
  screen.focus();
  if ($("relative").checked && !locked()) { screen.requestPointerLock(); return; }
  if (!$("relative").checked) pointer = position(e) ?? pointer;
  buttons |= BUTTONS[e.button] ?? 0;
  sendMouse();
});
window.addEventListener("mouseup", (e) => {
  const bit = BUTTONS[e.button] ?? 0;
  if (!(buttons & bit)) return;
  e.preventDefault();
  buttons &= ~bit;
  sendMouse();
});
screen.addEventListener("contextmenu", (e) => e.preventDefault());
screen.addEventListener("wheel", (e) => {
  e.preventDefault();
  if (e.deltaY) sendMouse(e.deltaY > 0 ? -1 : 1);
}, { passive: false });

// Tell the server we are still here while anything is held down.
setInterval(() => { if (mods || buttons || keys.size) send({ t: "alive" }); }, 200);

// Toolbar
for (const button of document.querySelectorAll("[data-combo]")) {
  button.onclick = () => {
    const [m, k] = COMBOS[button.dataset.combo];
    send({ t: "keys", mods: m, keys: k });
    setTimeout(() => send({ t: "keys", mods: 0, keys: [] }), 50);
    screen.focus();
  };
}
for (const button of document.querySelectorAll("[data-switch]")) {
  button.onclick = () => {
    if (current && confirm(`${button.textContent}: ${current}?`)) {
      send({ t: "switch", name: button.dataset.switch });
    }
    screen.focus();
  };
}
$("relative").onchange = () => { releaseAll(); if (locked()) document.exitPointerLock(); };
$("fullscreen").onclick = async () => {
  await screen.requestFullscreen();
  // Lets Esc, Win, Alt+Tab and so on reach the target (Chromium only).
  await navigator.keyboard?.lock?.();
  screen.focus();
};

refresh();
setInterval(refresh, 2000);
