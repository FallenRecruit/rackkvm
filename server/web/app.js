"use strict";

const $ = (id) => document.getElementById(id);
const screen = $("screen"), video = $("video"), canvas = $("canvas");
let stopH264 = null;

// The picture is MJPEG in an <img>, or H.264 decoded onto a <canvas>.
function picture() {
  return stopH264
    ? { box: canvas.getBoundingClientRect(), width: canvas.width, height: canvas.height }
    : { box: video.getBoundingClientRect(), width: video.naturalWidth, height: video.naturalHeight };
}

function stopPicture() {
  stopH264?.();
  stopH264 = null;
  canvas.hidden = true;
  canvas.width = canvas.height = 0;  // never leave another computer's picture up
  video.hidden = false;
  video.removeAttribute("src");
  screen.classList.remove("h264");
}

function startPicture(id) {
  stopPicture();
  if (!$("h264").checked) {
    video.src = `/api/${id}/stream?t=${Date.now()}`;
    return;
  }
  video.hidden = true;
  canvas.hidden = false;
  screen.classList.add("h264");
  stopH264 = playH264(id, canvas, (worked) => {
    // It never started: go back to MJPEG and say why the box is ticked off.
    if (!worked) {
      $("h264").checked = false;
      note("H.264 is not working here, so MJPEG is being used.");
    }
    setTimeout(() => { if (current === id) startPicture(id); }, worked ? 1000 : 0);
  });
}

if ("VideoDecoder" in window) {
  $("h264-choice").hidden = false;
  try { $("h264").checked = localStorage.getItem("h264") === "on"; } catch { /* off */ }
}
$("h264").onchange = () => {
  try { localStorage.setItem("h264", $("h264").checked ? "on" : "off"); } catch { /* not kept */ }
  if (current) startPicture(current);
  screen.focus();
};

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
let controlling = false, pressed = 0, shownRequests = "";
let mods = 0, buttons = 0;
const keys = new Set();
let pointer = { x: 0.5, y: 0.5 }, moved = false, rel = { x: 0, y: 0 };

function send(message) {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  if (!controlling && !["request", "take", "point", "ping"].includes(message.t)) {
    // A tap from someone only watching points at the spot.
    if (message.t === "abs" && message.buttons && !pressed) {
      socket.send(JSON.stringify({ t: "point", x: message.x, y: message.y }));
    }
    if (message.t === "abs") pressed = message.buttons;
    return;
  }
  socket.send(JSON.stringify(message));
}
const sendKeys = () => send({ t: "keys", mods, keys: [...keys].slice(0, 6) });

function releaseAll() {
  mods = 0; buttons = 0; keys.clear();
  send({ t: "release" });
}

function connect() {
  const id = current;
  socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/${id}/ws`);
  const connection = socket;
  socket.onmessage = (event) => {
    if (connection !== socket) return;  // switched to another computer meanwhile
    const message = JSON.parse(event.data);
    if (message.t === "status") {
      showStatus(message);
      showControl(message);
      showRequests(message.requests);
    } else if (message.t === "pong") {
      $("ping").textContent = `Ping ${Math.round(performance.now() - message.n)} ms`;
      $("ping").hidden = false;
    } else if (message.t === "point") {
      showPoint(message);
    }
  };
  socket.onopen = () => {
    // After a dropped connection the picture has stopped too, so load it again.
    if (dropped) startPicture(id);
    dropped = false;
    ping();
  };
  socket.onclose = () => {
    if (current !== id) return;
    leave();
    $("state").textContent = "Disconnected, retrying…";
    $("state").hidden = false;
    $("lights").hidden = $("locks").hidden = true;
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
  leave();
  if (old) old.close();
  connect();
  startPicture(id);
  for (const b of $("targets").children) b.setAttribute("aria-pressed", b.dataset.id === id);
  screen.focus();
}

// Clears everything that belongs to one connection.
function leave() {
  controlling = false;
  $("control").hidden = true;
  $("ping").hidden = true;
  showRequests([]);
  setControls();
}

const ping = () => send({ t: "ping", n: performance.now() });
setInterval(ping, 2000);

function setControls() {
  for (const b of document.querySelectorAll("[data-combo], [data-switch], #paste, #macros")) {
    b.disabled = !controlling;
  }
}

function showControl(s) {
  if (controlling && !s.control) {  // control has just moved to someone else
    mods = 0; buttons = 0; keys.clear();
    if (locked()) document.exitPointerLock();
  }
  if (controlling !== s.control) { controlling = s.control; setControls(); }
  $("control").hidden = s.control;
  $("control-text").textContent = `${s.holder || "Someone else"} has control. `
    + "Click the picture to point something out.";
  $("control-note").textContent = s.asked ? "Waiting for an answer…" : s.note;
  $("ask").disabled = s.asked;
  $("take").hidden = !s.admin;
}

// Rebuilt only when the list changes, so a button is not replaced mid-click.
function showRequests(list) {
  const ids = list.map((r) => r.id).join();
  if (ids === shownRequests) return;
  shownRequests = ids;
  $("requests").replaceChildren(...list.map((r) => {
    const box = document.createElement("div");
    const text = document.createElement("span");
    text.textContent = `${r.name} is asking for control.`;
    box.append(text);
    for (const [label, allow] of [["Allow", true], ["Decline", false]]) {
      const button = document.createElement("button");
      button.textContent = label;
      button.onclick = () => { send({ t: "answer", id: r.id, allow }); screen.focus(); };
      box.append(button);
    }
    return box;
  }));
}

// A flashing ring where someone without control clicked.
function showPoint({ x, y, name, colour }) {
  const { box, width, height } = picture(), outer = screen.getBoundingClientRect();
  if (!width) return;
  const scale = Math.min(box.width / width, box.height / height);
  const w = width * scale, h = height * scale;
  const mark = document.createElement("div");
  mark.className = "point";
  mark.style.setProperty("--point", colour);
  // Dark lettering on a light colour, white on a dark one.
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(colour.slice(i, i + 2), 16));
  mark.style.setProperty("--point-text", r * .299 + g * .587 + b * .114 > 150 ? "#000" : "#fff");
  mark.style.left = `${box.left - outer.left + (box.width - w) / 2 + x * w}px`;
  mark.style.top = `${box.top - outer.top + (box.height - h) / 2 + y * h}px`;
  const label = document.createElement("span");
  label.textContent = name;
  mark.append(label);
  screen.append(mark);
  setTimeout(() => mark.remove(), 3000);
}

$("ask").onclick = () => send({ t: "request" });
$("take").onclick = () => send({ t: "take" });
// Clicks and keys on these boxes are for this page, not the computer.
for (const panel of [$("control"), $("requests")]) {
  for (const type of ["mousedown", "contextmenu", "wheel", "keydown", "keyup",
                      "touchstart", "touchmove", "touchend", "touchcancel"]) {
    panel.addEventListener(type, (e) => e.stopPropagation());
  }
}
setControls();

function showStatus(s) {
  $("state").hidden = s.online;  // words only when there are no lights to show
  $("lights").hidden = $("locks").hidden = !s.online;
  for (const light of $("locks").children) {
    const on = !!s[light.dataset.lock];
    light.classList.toggle("on", on);
    light.setAttribute("aria-label", `${light.title} ${on ? "on" : "off"}`);
  }
  if (!s.online) { $("state").textContent = "No reply from the Pico"; return; }
  const usb = s.usb ? (s.suspended ? "suspended" : "connected") : "not connected";
  const lights = {
    power: [s.power === "on" ? "on" : s.power === "blink" ? "warn" : "", `Power ${s.power}`],
    hdd: [s.hdd ? "on" : "", `HDD ${s.hdd ? "active" : "idle"}`],
    usb: [s.usb ? (s.suspended ? "warn" : "on") : "", `USB ${usb}`],
  };
  for (const light of $("lights").children) {
    const [look, words] = lights[light.dataset.light];
    light.className = look;
    light.title = words;
    light.setAttribute("aria-label", words);
  }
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
    leave();
    stopPicture();
    $("state").textContent = "Choose a target"; $("state").hidden = false; $("lights").hidden = $("locks").hidden = true;
  }
  if (!list.length) {
    $("state").textContent = "No computers are available to you.";
    $("state").hidden = false;
    $("lights").hidden = $("locks").hidden = true;
  }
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
  const { box, width, height } = picture();
  if (!width) return null;
  const scale = Math.min(box.width / width, box.height / height);
  const w = width * scale, h = height * scale;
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
  if (!controlling) {  // point it out instead of clicking
    const at = position(e);
    if (at) send({ t: "point", ...at });
    return;
  }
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
