"use strict";
// Types on the target: used by the phone keyboard, paste and macros.

// US layout: character -> [modifiers, key code]
const CHARS = { " ": [0, KEYS.Space], "\n": [0, KEYS.Enter], "\t": [0, KEYS.Tab] };
for (const c of "abcdefghijklmnopqrstuvwxyz") {
  const code = KEYS["Key" + c.toUpperCase()];
  CHARS[c] = [0, code];
  CHARS[c.toUpperCase()] = [2, code];
}
[..."1234567890"].forEach((d, i) => {
  CHARS[d] = [0, KEYS["Digit" + d]];
  CHARS["!@#$%^&*()"[i]] = [2, KEYS["Digit" + d]];
});
[["-", "_", "Minus"], ["=", "+", "Equal"], ["[", "{", "BracketLeft"], ["]", "}", "BracketRight"],
 ["\\", "|", "Backslash"], [";", ":", "Semicolon"], ["'", '"', "Quote"], ["`", "~", "Backquote"],
 [",", "<", "Comma"], [".", ">", "Period"], ["/", "?", "Slash"]].forEach(([plain, shifted, name]) => {
  CHARS[plain] = [0, KEYS[name]];
  CHARS[shifted] = [2, KEYS[name]];
});
// Phone keyboards and word processors like to substitute these.
const PLAIN = { "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2014": "-", "\u2013": "-", "\u00a0": " " };

const pause = (ms) => new Promise((done) => setTimeout(done, ms));

let queue = Promise.resolve(), generation = 0, waiting = 0;

// Run steps in order. A step is dropped if typing was stopped, or if the
// connection it was meant for has gone, so it never reaches another target.
function enqueue(step) {
  const meant = generation, connection = socket;
  if (++waiting > 1) $("stop").hidden = false;
  queue = queue.then(async () => {
    if (meant === generation && connection === socket) await step();
    if (--waiting === 0) $("stop").hidden = true;
  });
}

function press(modifiers, code) {
  enqueue(async () => {
    send({ t: "keys", mods: modifiers, keys: code ? [code] : [] });
    await pause(8);
    send({ t: "keys", mods: 0, keys: [] });
    await pause(8);
  });
}

const delay = (ms) => enqueue(() => pause(ms));

// Returns how many characters have no key on a US keyboard.
function typeText(text) {
  let skipped = 0;
  for (const raw of text.replace(/\r\n?/g, "\n")) {
    const c = CHARS[PLAIN[raw] ?? raw];
    if (c) press(...c);
    else skipped++;
  }
  return skipped;
}

function stopTyping() {
  generation++;
}
// Background tabs run timers slowly, which would leave keys held down.
document.addEventListener("visibilitychange", () => { if (document.hidden) stopTyping(); });
$("stop").onclick = stopTyping;
