"use strict";

const $ = (id) => document.getElementById(id);

// Returns the response, or shows why it failed next to the form and returns null.
async function request(url, status, method = "GET", data) {
  const response = await fetch(url, data === undefined ? { method } : {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (response.status === 401) location.href = "/login.html";
  if (response.ok) return response;
  $(status).textContent = await response.text();
  return null;
}

// ------------------------------------------------------------------- Users

function showInvite(result, email) {
  $("link-box").hidden = !result.link;
  $("link").value = result.link ?? "";
  $("user-message").textContent = result.error
    ? `${result.error}.` : `Link emailed to ${email}.`;
}

function button(text, onclick, className = "") {
  const element = document.createElement("button");
  element.type = "button";
  element.textContent = text;
  element.className = className;
  element.onclick = onclick;
  return element;
}

// Tick boxes for the computers a user may use; each change is saved at once.
function computerChoices(user, computers, url) {
  const box = document.createElement("div");
  box.className = "choices";
  if (user.admin) box.textContent = "Can use every computer.";
  else if (!computers.length) box.textContent = "No computers have been added yet.";
  else {
    box.append(...computers.map((computer) => {
      const label = document.createElement("label");
      label.className = "check";
      const tick = document.createElement("input");
      tick.type = "checkbox";
      tick.value = computer.id;
      tick.checked = user.computers.includes(computer.id);
      tick.onchange = async () => {
        const chosen = [...box.querySelectorAll("input:checked")].map((i) => i.value);
        const saved = await request(`${url}/computers`, "user-message", "PUT",
                                    { computers: chosen });
        if (saved) $("user-message").textContent = `Saved access for ${user.first}.`;
        else loadUsers();
      };
      label.append(tick, ` ${computer.name}`);
      return label;
    }));
  }
  return box;
}

async function loadUsers() {
  const response = await request("/api/users", "user-message");
  const list = response && await request("/api/targets", "user-message");
  if (!list) return;
  const computers = await list.json();
  $("users").replaceChildren(...(await response.json()).map((user) => {
    const item = document.createElement("li");
    const text = document.createElement("span");
    text.textContent = `${user.first} ${user.last} (${user.email})`
      + (user.admin ? ", administrator" : "") + (user.invited ? ", invited" : "");
    const url = `/api/users/${encodeURIComponent(user.email)}`;
    item.append(text, button("Send password link", async () => {
      const sent = await request(`${url}/link`, "user-message", "POST", {});
      if (sent) showInvite(await sent.json(), user.email);
    }), button("Remove", async () => {
      if (!confirm(`Remove ${user.first} ${user.last}?`)) return;
      if (await request(url, "user-message", "DELETE")) {
        $("user-message").textContent = "Removed.";
        loadUsers();
      }
    }, "danger"), computerChoices(user, computers, url));
    return item;
  }));
}

$("add").onsubmit = async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData($("add")));
  data.admin = data.admin === "on";
  $("user-message").textContent = "Adding…";
  const response = await request("/api/users", "user-message", "POST", data);
  if (!response) return;
  showInvite(await response.json(), data.email);
  $("add").reset();
  loadUsers();
};

// ------------------------------------------------------------------- Email

const mail = $("mail").elements;

async function loadMail() {
  const response = await request("/api/mail", "mail-message");
  if (!response) return;
  const settings = await response.json();
  for (const name of ["host", "security", "port", "sender", "username", "url"]) {
    if (settings[name] !== undefined) mail[name].value = settings[name];
  }
  mail.any_hostname.checked = !!settings.any_hostname;
  if (!settings.url) mail.url.value = location.origin;
  mail.password.value = "";
  mail.password.placeholder = settings.has_password ? "Saved. Leave blank to keep it" : "";
}

$("mail").onsubmit = async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData($("mail")));
  if (await request("/api/mail", "mail-message", "PUT", data)) {
    await loadMail();
    $("mail-message").textContent = "Saved.";
  }
};

$("test").onclick = async () => {
  $("mail-message").textContent = "Sending the saved settings…";
  const response = await request("/api/mail/test", "mail-message", "POST", {});
  if (!response) return;
  const { error, to } = await response.json();
  $("mail-message").textContent = error ?? `Sent to ${to}.`;
};

// -------------------------------------------------------- Backup and reset

const maintenance = $("backup");

// The password field must be filled in for each of the three actions.
async function confirmed(url, extra = {}) {
  if (!maintenance.reportValidity()) return null;
  $("backup-message").textContent = "Working…";
  return request(url, "backup-message", "POST",
                 { password: maintenance.elements.password.value, ...extra });
}

maintenance.onsubmit = async (e) => {
  e.preventDefault();
  const response = await confirmed("/api/backup");
  if (!response) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await response.blob());
  link.download = `multikvm-backup-${new Date().toISOString().slice(0, 10)}.json`;
  link.click();
  URL.revokeObjectURL(link.href);
  $("backup-message").textContent = "Backup downloaded.";
};

$("restore").onclick = async () => {
  const file = maintenance.elements.file.files[0];
  if (!file) { $("backup-message").textContent = "Choose a backup file first."; return; }
  let backup;
  try {
    backup = JSON.parse(await file.text());
  } catch {
    $("backup-message").textContent = "That is not a MultiKVM backup file.";
    return;
  }
  if (!confirm("Replace all computers, macros, users and email settings with this backup? "
               + "Everyone will be signed out.")) return;
  if (await confirmed("/api/restore", { backup })) location.href = "/login.html";
};

$("factory-reset").onclick = async () => {
  if (!confirm("Erase all computers, macros, users and email settings? This cannot be undone.")) return;
  if (await confirmed("/api/factory-reset")) location.href = "/login.html";
};

loadUsers();
loadMail();
