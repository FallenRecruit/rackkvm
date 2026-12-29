"use strict";
// Phone and tablet support: touch gestures, on-screen keyboard and toolbar.
// Uses the state and helpers defined in app.js.

// ------------------------------------------------------------------- Toolbar

$("menu").onclick = () => {
  const open = $("tools").classList.toggle("open");
  $("menu").setAttribute("aria-expanded", open);
};
if (!screen.requestFullscreen) $("fullscreen").hidden = true;  // iPhone

// ------------------------------------------------------------------ Keyboard

const typing = $("typing");
const PADDING = "    ";  // gives Backspace something to delete
let typed = PADDING, sticky = 0;

// Press one key with any modifier buttons that are lit.
function tap(modifiers, code) {
  press(modifiers | sticky, code);
  setSticky(0);
}

function setSticky(value) {
  sticky = value;
  for (const b of document.querySelectorAll("[data-mod]")) {
    b.setAttribute("aria-pressed", (sticky & b.dataset.mod) !== 0);
  }
}

function resetTyping() {
  typing.value = typed = PADDING;
  typing.setSelectionRange(PADDING.length, PADDING.length);
}

// Compare with what was there before, so autocorrect rewrites work too.
typing.addEventListener("input", (e) => {
  const now = typing.value;
  let same = 0;
  while (same < now.length && same < typed.length && now[same] === typed[same]) same++;
  for (let i = same; i < typed.length; i++) tap(0, KEYS.Backspace);
  for (const raw of now.slice(same)) {
    const c = CHARS[PLAIN[raw] ?? raw];
    if (c) tap(...c);
  }
  typed = now;
  if (!e.isComposing || now.length > 200) resetTyping();
});
typing.addEventListener("compositionend", resetTyping);
typing.addEventListener("blur", () => {
  setSticky(0);
  showKeyboard(false);
});

function showKeyboard(show) {
  $("keybar").hidden = !show;
  $("keyboard").setAttribute("aria-pressed", show);
  if (show) {
    typing.focus();
    resetTyping();
  } else if (document.activeElement === typing) {
    typing.blur();
  }
}
$("keyboard").onclick = () => showKeyboard($("keybar").hidden);
// Buttons must not take focus, or the phone closes its keyboard.
for (const element of [$("keyboard"), $("keybar")]) {
  element.addEventListener("mousedown", (e) => e.preventDefault());
}
for (const b of document.querySelectorAll("[data-mod]")) {
  b.onclick = () => setSticky(sticky ^ b.dataset.mod);
}
for (const b of document.querySelectorAll("[data-key]")) {
  b.onclick = () => tap(0, KEYS[b.dataset.key]);
}

// Keep the key bar above the on-screen keyboard.
window.visualViewport?.addEventListener("resize", () => {
  document.body.style.height = `${window.visualViewport.height}px`;
  window.scrollTo(0, 0);
});

// --------------------------------------------------------------------- Touch

// One finger: tap = click, hold = right click, drag = move,
//             tap then drag = drag with the left button.
// Two fingers: tap = right click, swipe = scroll, pinch = zoom (then pan).
const SLOP = 10, HOLD_MS = 500, DOUBLE_MS = 300;
let touch = null, lastTap = 0, zoom = 1, pan = { x: 0, y: 0 };

const relative = () => $("relative").checked;

function applyZoom() {
  const w = screen.clientWidth * (zoom - 1) / 2, h = screen.clientHeight * (zoom - 1) / 2;
  pan.x = Math.max(-w, Math.min(w, pan.x));
  pan.y = Math.max(-h, Math.min(h, pan.y));
  for (const element of [video, canvas]) {
    element.style.transform = zoom === 1 ? "" : `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`;
  }
}

function pointAt(finger) {
  if (!relative()) pointer = position(finger) ?? pointer;
}

function click(button) {
  buttons = button;
  sendMouse();
  buttons = 0;
  sendMouse();
}

function twoFingers(list) {
  const [a, b] = list;
  return {
    x: (a.clientX + b.clientX) / 2,
    y: (a.clientY + b.clientY) / 2,
    spread: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY),
  };
}

screen.addEventListener("touchstart", (e) => {
  e.preventDefault();  // stops the browser also sending mouse events
  if (e.touches.length === 1) {
    const f = e.touches[0];
    touch = { x: f.clientX, y: f.clientY, lastX: f.clientX, lastY: f.clientY,
              moved: false, done: false, two: null,
              drag: Date.now() - lastTap < DOUBLE_MS };
    if (touch.drag) {
      pointAt(f);
      buttons = 1;
      sendMouse();
    } else {
      touch.hold = setTimeout(() => {
        pointAt(f);
        click(2);
        navigator.vibrate?.(30);
        touch.done = true;
      }, HOLD_MS);
    }
  } else if (e.touches.length === 2) {
    touch ??= { moved: false, done: false };  // both fingers landed at once
    clearTimeout(touch.hold);
    if (buttons) { buttons = 0; sendMouse(); }
    touch.two = twoFingers(e.touches);
    touch.start = touch.two;
    touch.mode = null;
    touch.scrolled = 0;
  }
}, { passive: false });

screen.addEventListener("touchmove", (e) => {
  e.preventDefault();
  if (!touch) return;
  if (touch.two) {
    if (e.touches.length < 2) return;
    const now = twoFingers(e.touches), last = touch.two;
    if (!touch.mode) {
      if (Math.abs(now.spread - touch.start.spread) > 30) touch.mode = "pinch";
      else if (Math.hypot(now.x - touch.start.x, now.y - touch.start.y) > SLOP) touch.mode = "swipe";
    }
    if (touch.mode === "pinch") {
      zoom = Math.max(1, Math.min(5, zoom * now.spread / last.spread));
      applyZoom();
    }
    if (touch.mode && zoom > 1) {
      pan.x += now.x - last.x;
      pan.y += now.y - last.y;
      applyZoom();
    } else if (touch.mode === "swipe") {
      // Fingers move the content, as on the phone itself.
      touch.scrolled += now.y - last.y;
      if (Math.abs(touch.scrolled) >= 30) {
        sendMouse(touch.scrolled > 0 ? 1 : -1);
        touch.scrolled = 0;
      }
    }
    touch.two = now;
    return;
  }
  if (touch.done) return;
  const f = e.touches[0];
  if (!touch.moved && Math.hypot(f.clientX - touch.x, f.clientY - touch.y) > SLOP) {
    touch.moved = true;
    clearTimeout(touch.hold);
  }
  if (touch.moved) {
    if (relative()) {
      rel.x += (f.clientX - touch.lastX) * 1.5;
      rel.y += (f.clientY - touch.lastY) * 1.5;
    } else {
      pointAt(f);
    }
    moved = true;  // app.js sends it on its next tick
  }
  touch.lastX = f.clientX;
  touch.lastY = f.clientY;
}, { passive: false });

function touchDone(e) {
  e.preventDefault();
  if (!touch || e.touches.length) return;
  clearTimeout(touch.hold);
  const cancelled = e.type === "touchcancel";
  if (touch.two) {
    if (!touch.mode && !cancelled) click(2);
  } else if (buttons) {
    if (moved) sendMouse();  // finish the drag where the finger lifted
    buttons = 0;
    sendMouse();
  } else if (!touch.moved && !touch.done && !cancelled) {
    pointAt(e.changedTouches[0]);
    click(1);
    lastTap = Date.now();
  }
  touch = null;
}
screen.addEventListener("touchend", touchDone, { passive: false });
screen.addEventListener("touchcancel", touchDone, { passive: false });
