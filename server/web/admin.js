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
  $("user-message").textContent = result.error ? `${result.error}.` : "";
  if (!result.error) toast(`Link emailed to ${email}.`);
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
        if (saved) toast(`Saved access for ${user.first}.`);
        else loadUsers();
      };
      label.append(tick, ` ${computer.name}`);
      return label;
    }));
  }
  return box;
}

function cell(row, content, className = "") {
  const element = document.createElement("td");
  element.className = className;
  element.append(content);
  row.append(element);
  return element;
}

function pill(text, kind) {
  const element = document.createElement("span");
  element.className = `pill ${kind}`;
  element.textContent = text;
  return element;
}

async function loadUsers() {
  const response = await request("/api/users", "user-message");
  const list = response && await request("/api/targets", "user-message");
  if (!list) return;
  const computers = await list.json();
  const me = await (await fetch("/api/me")).json();
  $("users").replaceChildren(...(await response.json()).flatMap((user) => {
    const row = document.createElement("tr"), access = document.createElement("tr");
    const url = `/api/users/${encodeURIComponent(user.email)}`;
    cell(row, `${user.first} ${user.last}`, "name");
    cell(row, user.email);
    cell(row, user.admin ? "Administrator" : "User");
    cell(row, user.invited ? pill("Invited", "wait") : pill("Active", "good"));
    const actions = cell(row, button("Send password link", async () => {
      const sent = await request(`${url}/link`, "user-message", "POST", {});
      if (sent) showInvite(await sent.json(), user.email);
    }), "buttons");
    // Nobody can remove their own account.
    if (user.email !== me.email) {
      actions.append(button("Remove", async () => {
        if (!confirm(`Remove ${user.first} ${user.last}?`)) return;
        if (await request(url, "user-message", "DELETE")) {
          $("user-message").textContent = "";
          toast("User removed.");
          loadUsers();
        }
      }, "danger"));
    }
    access.className = "access";
    cell(access, computerChoices(user, computers, url)).colSpan = 5;
    return [row, access];
  }));
}

$("new-user").onclick = () => {
  $("add").reset();
  $("add-message").textContent = "";
  $("add-dialog").showModal();
};
$("add-cancel").onclick = () => $("add-dialog").close();

$("add").onsubmit = async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData($("add")));
  data.admin = data.admin === "on";
  $("add-message").textContent = "Adding…";
  const response = await request("/api/users", "add-message", "POST", data);
  if (!response) return;
  $("add-dialog").close();
  showInvite(await response.json(), data.email);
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
    $("mail-message").textContent = "";
    toast("Email settings saved.");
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
  $("backup-message").textContent = "";
  toast("Backup downloaded.");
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

// --------------------------------------------------------------- Certificate

(() => {
  const form = document.getElementById("certificate");
  const say = (text) => { document.getElementById("cert-message").textContent = text; };
  const back = document.getElementById("cert-default");

  function show(info) {
    const date = new Date(info.expires * 1000).toLocaleDateString();
    document.getElementById("cert-now").replaceChildren(...[
      info.uploaded ? "Uploaded here" : "Made by the installer",
      `For: ${info.names.join(", ")}`,
      `Issued by: ${info.issuer || "unknown"}`,
      `Expires: ${date}`,
    ].map((text) => Object.assign(document.createElement("li"), { textContent: text })));
    back.hidden = !info.uploaded;
  }

  async function change(data) {
    say("Working…");
    const response = await fetch("/api/certificate", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: form.elements.password.value, ...data }),
    });
    if (!response.ok) { say(await response.text()); return; }
    show(await response.json());
    form.reset();
    say("");
    toast("Certificate changed. Reload the page to use it.");
  }

  fetch("/api/certificate").then(async (r) => {
    if (r.ok) show(await r.json());
    else say(await r.text());
  });

  form.onsubmit = async (e) => {
    e.preventDefault();
    const [cert, key] = [form.elements.cert.files[0], form.elements.key.files[0]];
    if (cert.size > 100000 || key.size > 100000) { say("Those files are too large."); return; }
    change({ cert: await cert.text(), key: await key.text() });
  };

  back.onclick = () => {
    if (!form.elements.password.value) { say("Enter your password first."); return; }
    if (confirm("Go back to the installer's certificate?")) change({ default: true });
  };
})();

// ------------------------------------------------------------------ Branding

(() => {
  const form = document.getElementById("branding");
  const say = (text) => { document.getElementById("brand-message").textContent = text; };
  const image = document.getElementById("brand-logo");
  const remove = document.getElementById("brand-remove");
  let logo; // undefined keeps the saved one, "" takes it off

  function preview(url) {
    image.hidden = remove.hidden = !url;
    if (url) image.src = url;
  }

  // Whatever is chosen is redrawn as a square PNG, which is what gets stored.
  async function square(file) {
    const source = new Image();
    source.src = URL.createObjectURL(file);
    await source.decode();
    let data = "";
    for (const size of [512, 256, 128]) {
      const canvas = Object.assign(document.createElement("canvas"), { width: size, height: size });
      const width = source.naturalWidth || size, height = source.naturalHeight || size;
      const scale = Math.min(size / width, size / height);
      canvas.getContext("2d").drawImage(source, (size - width * scale) / 2,
        (size - height * scale) / 2, width * scale, height * scale);
      data = canvas.toDataURL("image/png");
      if (data.length < 390000) break;
    }
    URL.revokeObjectURL(source.src);
    return data;
  }

  form.file.onchange = async () => {
    if (!form.file.files.length) return;
    try {
      logo = await square(form.file.files[0]);
    } catch {
      say("That image could not be read.");
      return;
    }
    preview(logo);
    say("Press Save to apply.");
  };
  remove.onclick = () => {
    logo = "";
    form.file.value = "";
    preview("");
    say("Press Save to apply.");
  };
  form.colour.oninput = () => { form.custom.checked = true; };

  form.onsubmit = async (e) => {
    e.preventDefault();
    say("Saving…");
    const response = await fetch("/api/branding", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: form.elements.name.value,
                             colour: form.custom.checked ? form.colour.value : "", logo }),
    });
    if (!response.ok) { say(await response.text()); return; }
    location.reload(); // the name and colours are part of the page itself
  };

  fetch("/api/branding").then((r) => (r.ok ? r.json() : null)).then((saved) => {
    if (!saved) return;
    form.elements.name.value = saved.name || "";
    form.custom.checked = !!saved.colour;
    if (saved.colour) form.colour.value = saved.colour;
    preview(saved.logo ? `data:image/png;base64,${saved.logo}` : "");
  });
})();

// ----------------------------------------------------------------- Audit log

(() => {
  const say = (text) => { document.getElementById("audit-message").textContent = text; };

  // Worked out from the wording, so entries made before this filter sort too.
  const CATEGORIES = [
    ["Users", /^(Added user|Removed user|Sent .* a password link|Set the computers for|Set up the box)/],
    ["Personal settings", /^(Changed their|Set a password from)/],
    ["Devices", /^Computers:/],
    ["Email", /^Changed the email settings/],
    ["Branding", /^Changed the branding/],
    ["Certificate", /certificate/],
    ["Updates and power", /^(Started a software update|Rebooted|Shut down)/],
    ["Backup and reset", /^(Downloaded a backup|Restored a backup|Factory reset)/],
  ];
  const category = (action) => (CATEGORIES.find(([, pattern]) => pattern.test(action)) || ["Other"])[0];
  const picker = document.getElementById("audit-category");
  picker.append(new Option("All categories", ""),
    ...CATEGORIES.map(([name]) => new Option(name)));
  let entries = [];

  function show() {
    const shown = entries.filter((e) => !picker.value || category(e.action) === picker.value);
    say(shown.length ? "" : entries.length ? "Nothing in this category." : "Nothing has been changed yet.");
    document.getElementById("audit").replaceChildren(...shown.map((e) => {
      const row = document.createElement("tr");
      for (const text of [new Date(e.time * 1000).toLocaleString(), e.user, e.address, category(e.action), e.action]) {
        row.append(Object.assign(document.createElement("td"), { textContent: text }));
      }
      return row;
    }));
  }

  async function load() {
    const response = await fetch("/api/audit");
    if (!response.ok) { say("Could not load the log. Log in again?"); return; }
    entries = await response.json();
    show();
  }

  picker.onchange = show;
  document.getElementById("audit-refresh").onclick = load;
  // Fresh each time the category is opened.
  addEventListener("hashchange", () => { if (location.hash === "#audit") load(); });
  load();
})();
