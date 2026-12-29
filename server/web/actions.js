"use strict";
// Paste, screenshot and saved macros.

function note(text) {
  $("note").textContent = text;
  clearTimeout(note.timer);
  note.timer = setTimeout(() => { $("note").textContent = ""; }, 5000);
}

function ready() {
  if (current && socket && socket.readyState === WebSocket.OPEN) return true;
  note("Choose a target first");
  return false;
}

// --------------------------------------------------------------------- Paste

const pasteDialog = $("paste-dialog"), pasteText = $("paste-text");

$("paste").onclick = () => {
  if (!ready()) return;
  releaseAll();
  $("paste-caps").hidden = !$("state").textContent.includes("CAPS");
  pasteDialog.returnValue = "";
  pasteDialog.showModal();
  pasteText.focus();
};
pasteDialog.addEventListener("close", () => {
  if (pasteDialog.returnValue === "type") {
    const skipped = typeText(pasteText.value);
    if (skipped) note(`Skipped ${skipped} characters not on a US keyboard`);
  }
  pasteText.value = "";  // may well have held a password
  screen.focus();
});

// ---------------------------------------------------------------- Screenshot

$("screenshot").onclick = async () => {
  if (!current) { note("Choose a target first"); return; }
  const id = current;
  const response = await fetch(`/api/${id}/snapshot`);
  if (!response.ok) { note("Screenshot failed"); return; }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await response.blob());
  link.download = `${id}-${new Date().toISOString().slice(0, 19).replace(/:/g, "-")}.jpg`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  screen.focus();
};

// -------------------------------------------------------------------- Macros

const macroDialog = $("macro-dialog");
let macros = [];

const NAMED = {
  enter: "Enter", esc: "Escape", tab: "Tab", space: "Space", backspace: "Backspace",
  delete: "Delete", del: "Delete", insert: "Insert", home: "Home", end: "End",
  pageup: "PageUp", pagedown: "PageDown", up: "ArrowUp", down: "ArrowDown",
  left: "ArrowLeft", right: "ArrowRight", capslock: "CapsLock", printscreen: "PrintScreen",
};
const HELD = { ctrl: 1, shift: 2, alt: 4, win: 8, altgr: 64 };

function combo(text) {
  let modifiers = 0, code = 0;
  for (const part of text.toLowerCase().split("+").map((s) => s.trim())) {
    if (part in HELD) { modifiers |= HELD[part]; continue; }
    const key = /^[a-z]$/.test(part) ? KEYS["Key" + part.toUpperCase()]
      : /^f([1-9]|1[0-2])$/.test(part) ? KEYS[part.toUpperCase()]
      : NAMED[part] ? KEYS[NAMED[part]]
      : CHARS[part]?.[1];
    if (!key || code) throw new Error(`Unknown key combination: ${text}`);
    code = key;
  }
  return [modifiers, code];
}

// Check the whole macro before anything is typed.
function parse(steps) {
  const actions = [];
  for (const line of steps.split("\n")) {
    const match = /^\s*(\S+)(?: (.*))?$/.exec(line);
    if (!match) continue;  // blank line
    const [, command, rest = ""] = match;
    if (command === "type") {
      actions.push(() => typeText(rest));
    } else if (command === "key") {
      const keys = combo(rest);
      actions.push(() => press(...keys));
    } else if (command === "wait" && /^\d+$/.test(rest.trim())) {
      actions.push(() => delay(Math.min(Number(rest), 60000)));
    } else {
      throw new Error(`Cannot read this line: ${line}`);
    }
  }
  return actions;
}

function run(macro) {
  if (!ready()) return;
  try {
    for (const action of parse(macro.steps)) action();
  } catch (error) {
    note(error.message);
  }
}

async function load() {
  const response = await fetch("/api/macros");
  if (response.ok) macros = await response.json();
  list();
}

async function save(changed) {
  const response = await fetch("/api/macros", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(changed),
  });
  if (!response.ok) throw new Error("Could not save. Log in again?");
  macros = await response.json();
  list();
}

function button(text, action) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = text;
  b.onclick = action;
  return b;
}

function list() {
  $("macro-list").replaceChildren(...macros.map((macro) => {
    const item = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = macro.name;
    item.append(
      name,
      button("Run", () => { macroDialog.close(); run(macro); }),
      button("Edit", () => {
        $("macro-name").value = macro.name;
        $("macro-steps").value = macro.steps;
      }),
      button("Delete", async () => {
        if (!confirm(`Delete macro "${macro.name}"?`)) return;
        try {
          await save(macros.filter((m) => m !== macro));
        } catch (error) {
          $("macro-error").textContent = error.message;
        }
      }),
    );
    return item;
  }));
}

$("macros").onclick = () => {
  releaseAll();
  $("macro-error").textContent = "";
  macroDialog.showModal();
  load();
};
$("macro-close").onclick = () => macroDialog.close();
macroDialog.addEventListener("close", () => screen.focus());

// Saving under an existing name replaces that macro.
$("macro-form").onsubmit = async (e) => {
  e.preventDefault();
  const macro = { name: $("macro-name").value.trim(), steps: $("macro-steps").value };
  try {
    parse(macro.steps);
    await save([...macros.filter((m) => m.name !== macro.name), macro]);
    $("macro-form").reset();
    $("macro-error").textContent = "";
  } catch (error) {
    $("macro-error").textContent = error.message;
  }
};

// -------------------------------------------------------------------- Update

const updateDialog = $("update-dialog");
let updateTimer = null;

async function updateStatus() {
  let info;
  try {
    const response = await fetch("/api/update");
    if (response.status === 401) { location.href = "/login.html"; return; }
    info = await response.json();
  } catch {
    $("update-status").textContent = "Restarting\u2026 you will need to log in again.";
    return;
  }
  const running = info.state === "running";
  $("update-version").textContent = info.version;
  $("update-repo").textContent = info.repo
    ? `From ${info.repo}` : "No repository set. Edit /etc/multikvm/update.conf on the box.";
  const when = info.time ? new Date(info.time * 1000).toLocaleString() : "";
  $("update-status").textContent = running ? `${info.message}\u2026`
    : info.message ? `Last update (${when}): ${info.message}` : "";
  $("update-start").disabled = running || !info.repo;
}

$("update").onclick = () => {
  releaseAll();
  updateDialog.showModal();
  updateStatus();
  updateTimer = setInterval(updateStatus, 2000);
};
updateDialog.addEventListener("close", () => { clearInterval(updateTimer); screen.focus(); });
$("update-close").onclick = () => updateDialog.close();
$("update-start").onclick = async () => {
  if (!confirm("Update now? Anyone using the KVM will be disconnected.")) return;
  $("update-start").disabled = true;
  const response = await fetch("/api/update", { method: "POST" });
  if (!response.ok) $("update-status").textContent = "Could not start. Log in again?";
  else updateStatus();
};
