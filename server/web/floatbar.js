"use strict";

// The optional floating toolbar: both top bars as one panel over the picture,
// dragged by its handle. Where it was left is remembered in this browser, since
// it depends on the size of the screen.
(() => {
  const bar = document.querySelector("header");
  const handle = document.getElementById("drag");
  const KEY = "toolbarAt", EDGE = 8;
  let at = null;  // null: top centre
  try { at = JSON.parse(localStorage.getItem(KEY)); } catch { /* start at the top */ }

  // Keep all of it on screen, or as much as fits.
  function place() {
    if (!document.body.classList.contains("floating")) {
      bar.style.left = bar.style.top = "";
      return;
    }
    const room = { x: innerWidth - bar.offsetWidth, y: innerHeight - bar.offsetHeight };
    const want = at ?? { x: room.x / 2, y: EDGE };
    bar.style.left = `${Math.max(0, Math.min(want.x, room.x))}px`;
    bar.style.top = `${Math.max(0, Math.min(want.y, room.y))}px`;
  }

  function moveTo(x, y) {
    at = { x, y };
    place();
    at = { x: bar.offsetLeft, y: bar.offsetTop };
    localStorage.setItem(KEY, JSON.stringify(at));
  }

  let grip = null;
  handle.addEventListener("pointerdown", (e) => {
    e.preventDefault();  // leaves the keyboard with the computer
    grip = { x: e.clientX - bar.offsetLeft, y: e.clientY - bar.offsetTop };
    handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener("pointermove", (e) => {
    if (grip) moveTo(e.clientX - grip.x, e.clientY - grip.y);
  });
  for (const type of ["pointerup", "pointercancel"]) {
    handle.addEventListener(type, () => {
      grip = null;
      document.getElementById("screen").focus();  // carry on typing
    });
  }
  handle.addEventListener("dblclick", () => {
    at = null;
    localStorage.removeItem(KEY);
    place();
  });
  handle.addEventListener("keydown", (e) => {
    const step = { ArrowLeft: [-20, 0], ArrowRight: [20, 0], ArrowUp: [0, -20], ArrowDown: [0, 20] }[e.key];
    if (!step) return;
    e.preventDefault();
    moveTo(bar.offsetLeft + step[0], bar.offsetTop + step[1]);
  });

  // Fading: gone while the pointer is well away, back as it comes near.
  const NEAR = 80;  // pixels
  let fading = false;

  function show(yes) {
    // Never while in use: being dragged, a menu open, or worked from the keyboard.
    const busy = grip || !document.getElementById("user-panel").hidden || bar.querySelector(":focus-visible");
    bar.classList.toggle("faded", !yes && fading && !busy);
  }

  function near(x, y) {
    const box = bar.getBoundingClientRect();
    return x > box.left - NEAR && x < box.right + NEAR && y > box.top - NEAR && y < box.bottom + NEAR;
  }

  // Capture, because the picture and the overlays on it may stop these.
  for (const type of ["pointermove", "pointerdown"]) {
    addEventListener(type, (e) => {
      // A locked pointer (relative mouse) has no position: it is in the computer.
      show(!document.pointerLockElement && near(e.clientX, e.clientY));
    }, true);
  }
  document.documentElement.addEventListener("pointerleave", (e) => {
    if (e.pointerType === "mouse") show(false);
  });
  bar.addEventListener("focusin", () => show(true));

  addEventListener("resize", place);
  new ResizeObserver(place).observe(bar);  // Menu opened, lights appeared, and so on

  window.floatBars = (on, fade) => {
    fading = on && fade;
    show(true);
    document.body.classList.toggle("floating", on);
    place();
  };
})();
