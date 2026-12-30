"use strict";

// The sidebar shared by the account, settings and admin pages. Each category is a
// <section data-section> on one of them, chosen by the part after "#".
(() => {
  const PAGES = [
    ["/profile.html", "account", "My account", "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0"],
    ["/profile.html", "preferences", "Preferences", "M4 6h10M18 6h2M4 12h2M10 12h10M4 18h12M20 18h0M14 4v4M8 10v4M18 16v4"],
    ["/profile.html", "video", "Video", "M2 6h14v12H2zM16 10l6-4v12l-6-4"],
    ["/settings.html", "status", "Status", "M3 12h4l3-8 4 16 3-8h4"],
    ["/settings.html", "computers", "Devices", "M3 4h18v12H3zM8 21h8M12 16v5"],
    ["/admin.html", "users", "Users", "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21a7 7 0 0 1 14 0M16 3.5a4 4 0 0 1 0 7.5M18 14.5a7 7 0 0 1 4 6.5"],
    ["/admin.html", "email", "Email", "M3 5h18v14H3zM3 7l9 6 9-6"],
    ["/admin.html", "certificate", "Certificate", "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM8.5 12l2.5 2.5 4.5-4.5"],
    ["/admin.html", "branding", "Branding", "M4 20l4-1L19 8l-3-3L5 16zM14 7l3 3"],
    ["/admin.html", "audit", "Audit log", "M6 3h9l4 4v14H6zM15 3v4h4M9 12h7M9 16h7"],
    ["/settings.html", "system", "Updates and power", "M12 3v9M6.5 6.5a8 8 0 1 0 11 0"],
    ["/admin.html", "backup", "Backup and reset", "M4 4h16v5H4zM5 9v11h14V9M10 13h4"],
  ];
  const aside = document.querySelector("aside");
  aside.innerHTML = `
    <span class="brand">MultiKVM</span>
    <div class="side-nav">
      <a href="/">${icon("M15 18l-6-6 6-6")}Back to computers</a>
      ${PAGES.map(([page, id, label, path]) =>
        `<a href="${page}#${id}" data-link="${id}"${page === "/profile.html" ? "" : " data-admin hidden"}>`
        + `${icon(path)}${label}</a>`).join("")}
    </div>
    <select class="side-select" aria-label="Settings category"></select>
    <div class="account">
      <strong data-email></strong><span data-role></span>
      <button type="button" data-theme-toggle>Light / dark</button>
      <button type="button" data-signout>Sign out</button>
      <small data-version></small>
    </div>`;

  function icon(path) {
    return `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
  }

  // The same categories as a drop-down, for people who prefer that on a phone.
  const select = aside.querySelector(".side-select");
  let admin = false;
  function fill(id) {
    select.replaceChildren(...PAGES.filter(([page]) => admin || page === "/profile.html")
      .map(([page, key, label]) => new Option(label, `${page}#${key}`)));
    select.value = `${PAGES.find(([, key]) => key === id)[0]}#${id}`;
  }
  select.onchange = () => { location.href = select.value; };
  window.menuStyle = (style) => aside.classList.toggle("dropdown", style === "dropdown");

  const sections = [...document.querySelectorAll("[data-section]")];
  let open;
  function show() {
    const id = sections.some((s) => s.dataset.section === location.hash.slice(1))
      ? location.hash.slice(1) : sections[0].dataset.section;
    open = id;
    fill(id);
    for (const s of sections) s.hidden = s.dataset.section !== id;
    for (const a of aside.querySelectorAll("[data-link]")) {
      a.classList.toggle("here", a.dataset.link === id);
    }
    scrollTo(0, 0);
  }
  addEventListener("hashchange", show);
  show();

  // A short confirmation in the corner. Problems stay next to their form.
  const box = document.createElement("div");
  box.className = "toast";
  box.setAttribute("role", "status");
  box.hidden = true;
  document.body.append(box);
  let timer;
  window.toast = (text) => {
    box.textContent = text;
    box.hidden = false;
    clearTimeout(timer);
    timer = setTimeout(() => { box.hidden = true; }, 4000);
  };

  const get = (url) => fetch(url).then((r) => r.ok ? r.json() : null);
  get("/api/me").then((user) => {
    if (!user) return;
    for (const a of aside.querySelectorAll("[data-admin]")) a.hidden = !user.admin;
    admin = user.admin;
    fill(open);
    menuStyle(user.menu);
    aside.querySelector("[data-email]").textContent = user.email;
    aside.querySelector("[data-role]").textContent = user.admin ? "Administrator" : "User";
  });
  get("/api/update").then((info) => {
    if (info) aside.querySelector("[data-version]").textContent = `Version ${info.version}`;
  });
  aside.querySelector("[data-signout]").onclick = async () => {
    await fetch("/api/logout", { method: "POST" });
    location.href = "/login.html";
  };
})();
