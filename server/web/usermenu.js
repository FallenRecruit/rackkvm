"use strict";

// The main page's personal preferences, and the optional user icon menu.
(() => {
  const menu = document.getElementById("user-menu");
  const button = document.getElementById("user-button");
  const panel = document.getElementById("user-panel");

  function show(open) {
    panel.hidden = !open;
    button.setAttribute("aria-expanded", open);
  }
  button.onclick = () => show(panel.hidden);
  // Capture, because the picture swallows clicks and touches.
  document.addEventListener("pointerdown", (e) => { if (!menu.contains(e.target)) show(false); }, true);
  document.addEventListener("touchstart", (e) => { if (!menu.contains(e.target)) show(false); }, true);
  menu.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { show(false); button.focus(); }
  });
  document.getElementById("signout").onclick = async () => {
    await fetch("/api/logout", { method: "POST" });
    location.href = "/login.html";
  };

  // Also on returning with Back, after the preference was changed.
  addEventListener("pageshow", async () => {
    const response = await fetch("/api/me");
    if (!response.ok) return;
    const user = await response.json();
    document.body.classList.toggle("lamps-row", user.lamps === "row");
    floatBars(user.bars === "floating", user.fade === "away");
    const icon = user.button === "icon";
    menu.hidden = !icon;
    document.getElementById("settings-button").hidden = icon;
    document.querySelector("header").classList.toggle("usermenu", icon);
    document.getElementById("user-name").textContent = `${user.first} ${user.last}`;
    show(false);
  });
})();
