"use strict";

const $ = (id) => document.getElementById(id);
const RESOLUTIONS = ["1920x1080", "1680x1050", "1280x1024", "1280x720", "1024x768", "800x600"];
let devices = { video: [], serial: [] };
let changed = false;

async function request(url, options) {
  const response = await fetch(url, options);
  if (response.status === 401) location.href = "/login.html";
  return response;
}

const say = (text) => { $("message").textContent = text; };
const field = (box, name) => box.querySelector(`[data-field="${name}"]`);

function fill(select, choices, value) {
  select.replaceChildren(new Option("Choose…", ""), ...choices.map(
    ([v, label]) => new Option(label, v)));
  select.value = value;
}

function fillDevices(box, values) {
  for (const kind of ["video", "serial"]) {
    fill(field(box, kind), devices[kind].map(
      (d) => [d.path, d.present ? d.label : `${d.label} (not plugged in)`]), values[kind]);
  }
}

function addComputer(target) {
  const box = $("computer").content.firstElementChild.cloneNode(true);
  for (const name of ["name", "id", "fps"]) field(box, name).value = target[name];
  const resolutions = [...new Set([...RESOLUTIONS, target.resolution])];
  fill(field(box, "resolution"), resolutions.map((r) => [r, r]), target.resolution);
  fillDevices(box, target);
  // A preview shows what is saved, so it is only offered for saved computers.
  const preview = box.querySelector("[data-preview]");
  preview.hidden = !target.saved;
  preview.onclick = () => {
    const picture = box.querySelector("[data-picture]");
    picture.hidden = false;
    picture.src = `/api/${target.id}/snapshot?t=${Date.now()}`;
  };
  box.querySelector("[data-pico]").textContent =
    !target.saved ? "" : target.online ? "Pico replying" : "No reply from the Pico";
  box.querySelector("[data-pico]").classList.toggle("ok", !!target.online);
  box.querySelector("[data-remove]").onclick = () => {
    if (!confirm(`Remove ${field(box, "name").value || "this computer"}?`)) return;
    box.remove();
    changed = true;
    say("Press Save to apply.");
  };
  $("computers").append(box);
}

const boxes = () => [...$("computers").children];
let savedIds = [];

// The ID is what user access and addresses hang off, so it is made once, from the
// first name saved, and never changes. A removed computer's ID is not handed on
// in the same save, or its users would get the new one.
function newId(name, used) {
  const base = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 20).replace(/^-+|-+$/g, "") || "pc";
  let id = base;
  for (let n = 2; used.has(id); n++) id = `${base.slice(0, 19 - String(n).length)}-${n}`;
  return id;
}

function readAll() {
  const entries = boxes().map(read);
  const used = new Set([...savedIds, ...entries.map((e) => e.id)]);
  for (const entry of entries) {
    if (entry.id) continue;
    entry.id = newId(entry.name, used);
    used.add(entry.id);
  }
  return entries;
}
const read = (box) => Object.fromEntries(
  ["id", "name", "video", "serial", "resolution", "fps"].map((n) => [n, field(box, n).value]));

async function load() {
  const response = await request("/api/settings");
  if (!response.ok) { say("Could not load the settings."); return; }
  const data = await response.json();
  devices = data.devices;
  savedIds = data.targets.map((t) => t.id);
  $("computers").replaceChildren();
  for (const target of data.targets) addComputer({ ...target, saved: true });
  changed = false;
}

$("add").onclick = () => {
  const names = new Set(boxes().map((b) => field(b, "name").value));
  let n = 1;
  while (names.has(`Computer ${n}`)) n++;
  // Preselect devices that no other computer is using.
  const free = (kind) => devices[kind].find(
    (d) => d.present && !boxes().some((b) => field(b, kind).value === d.path))?.path ?? "";
  addComputer({ id: "", name: `Computer ${n}`, video: free("video"),
                serial: free("serial"), resolution: "1920x1080", fps: 60 });
  changed = true;
};

// Refreshes the device lists without losing what has been typed.
$("rescan").onclick = async () => {
  const response = await request("/api/settings");
  if (!response.ok) return;
  devices = (await response.json()).devices;
  for (const box of boxes()) fillDevices(box, read(box));
  const count = (kind) => devices[kind].filter((d) => d.present).length;
  say(`Found ${count("video")} capture and ${count("serial")} serial devices.`);
};

$("form").oninput = () => { changed = true; };
$("form").onsubmit = async (e) => {
  e.preventDefault();
  say("Saving…");
  const response = await request("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(readAll()),
  });
  if (!response.ok) { say(await response.text()); return; }
  await load();
  say("");
  toast("Saved.");
};
window.addEventListener("beforeunload", (e) => { if (changed) e.preventDefault(); });

// -------------------------------------------------------------------- Update

let shownVersion;

function changelog(changes) {
  $("changelog-empty").hidden = changes.length > 0;
  $("changelog").hidden = !changes.length;
  $("changelog").replaceChildren(...changes.map((c) => {
    const item = document.createElement("li");
    item.append(Object.assign(document.createElement("small"),
      { textContent: [c.version, c.date].filter(Boolean).join(" · ") }), c.change);
    return item;
  }));
}

async function updateStatus() {
  let info;
  try {
    info = await (await request("/api/update")).json();
  } catch {
    $("update-status").textContent = "Restarting… you will need to log in again.";
    return;
  }
  const running = info.state === "running";
  $("update-version").textContent = info.version;
  // Only when it changes, so scrolling is not undone every few seconds.
  if (info.version !== shownVersion) {
    shownVersion = info.version;
    changelog(info.changes);
  }
  $("update-repo").textContent = info.repo
    ? `From ${info.repo}` : "No repository set. Edit /etc/multikvm/update.conf on the box.";
  const when = info.time ? new Date(info.time * 1000).toLocaleString() : "";
  $("update-status").textContent = running ? `${info.message}…`
    : info.message ? `Last update (${when}): ${info.message}` : "";
  $("update-start").disabled = running || !info.repo;
}

$("update-start").onclick = async () => {
  if (!confirm("Update now? Anyone using the KVM will be disconnected.")) return;
  $("update-start").disabled = true;
  const response = await request("/api/update", { method: "POST" });
  if (!response.ok) $("update-status").textContent = "Could not start. Log in again?";
  else updateStatus();
};

// ------------------------------------------------------------------- Status

let previous;

function list(id, lines, empty) {
  $(id).replaceChildren(...(lines.length ? lines : [empty]).map((text) => {
    const item = document.createElement("li");
    item.textContent = text;
    return item;
  }));
}

function rate(bytesPerSecond) {
  const bits = bytesPerSecond * 8;
  if (bits >= 1e6) return `${(bits / 1e6).toFixed(1)} Mbit/s`;
  return `${(bits / 1e3).toFixed(1)} kbit/s`;
}

const duration = (s) => s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min`
  : `${Math.floor(s / 3600)} h ${Math.floor(s / 60) % 60} min`;

async function status() {
  let now;
  try {
    const response = await request("/api/status");
    if (!response.ok) return;
    now = await response.json();
  } catch {
    return;  // restarting; try again next time
  }
  // A rate needs two readings of the same counter.
  const speed = (group, key, item, field) => {
    const old = previous?.[group].find((o) => o[key] === item[key]);
    return old ? rate(Math.max(0, item[field] - old[field]) / (now.time - previous.time)) : "…";
  };
  // Raw numbers for the graphs, once there are two readings to compare.
  if (previous) {
    const per = (group, key, item, field) => {
      const old = previous[group].find((o) => o[key] === item[key]);
      return old ? Math.max(0, item[field] - old[field]) / (now.time - previous.time) : 0;
    };
    graphs("network", now.network.map((n) => ({
      key: n.name, title: n.name, names: ["In", "Out"],
      values: [per("network", "name", n, "rx"), per("network", "name", n, "tx")],
    })));
    graphs("usb", now.usb.map((u) => ({
      key: u.id, title: u.name, names: ["Video", "Serial"],
      values: [per("usb", "id", u, "video"), per("usb", "id", u, "serial")],
    })));
  }
  list("viewers", now.viewers.map((v) =>
    `${v.user}, ${v.address} (${v.browser}), viewing ${v.computer} for ${duration(v.seconds)}`),
    "Nobody is viewing a computer.");
  list("network", now.network.map((n) =>
    `${n.name}: ${speed("network", "name", n, "rx")} in, ${speed("network", "name", n, "tx")} out`),
    "No network port is connected.");
  list("usb", now.usb.map((u) =>
    `${u.name}: video ${speed("usb", "id", u, "video")}, serial ${speed("usb", "id", u, "serial")}`),
    "No computers added.");
  previous = now;
}

status();
setInterval(status, 2000);

// ----------------------------------------------------------------- KVM box

const POWER = {
  reboot: { title: "Reboot", word: "reboot",
    question: "Reboot the KVM box? Anyone using it will be disconnected.",
    done: "Rebooting. Reload this page in a minute and log in again." },
  poweroff: { title: "Shut down", word: "shutdown",
    question: "Shut down the KVM box? You cannot turn it back on from this page.",
    done: "Shutting down. Use the power button on the box to start it again." },
};
let chosen;
// Phones like to capitalise, and "shut down" is a fair way to type it.
const typed = () => $("power-word").value.replace(/\s/g, "").toLowerCase() === POWER[chosen].word;
$("power-word").oninput = () => { $("power-go").disabled = !typed(); };

for (const button of document.querySelectorAll("[data-power]")) {
  button.onclick = () => {
    chosen = button.dataset.power;
    const { title, word, question } = POWER[chosen];
    $("power-title").textContent = $("power-go").textContent = title;
    $("power-go").className = chosen === "poweroff" ? "danger" : "primary";
    $("power-question").textContent = question;
    $("power-prompt").textContent = `Type ${word} to confirm`;
    $("power-word").value = "";
    $("power-go").disabled = true;
    $("power-confirm").returnValue = "";
    $("power-confirm").showModal();
  };
}

$("power-confirm").onclose = async () => {
  if ($("power-confirm").returnValue !== "go" || !typed()) return;
  const response = await request("/api/power", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: chosen }),
  });
  $("power-status").textContent = response.ok ? POWER[chosen].done : await response.text();
};

load();
updateStatus();
setInterval(updateStatus, 3000);
