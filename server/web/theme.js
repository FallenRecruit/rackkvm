"use strict";

// Loaded in <head> so the page never flashes the wrong colours.
(() => {
  const root = document.documentElement;
  let saved = null;
  try { saved = localStorage.getItem("theme"); } catch { /* storage turned off */ }
  const system = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  root.dataset.theme = saved === "dark" || saved === "light" ? saved : system;
  const bar = () => document.querySelector('meta[name="theme-color"]')
    ?.setAttribute("content", root.dataset.theme === "dark" ? "#12161f" : "#ffffff");
  bar();

  document.addEventListener("click", (e) => {
    if (!e.target.closest("[data-theme-toggle]")) return;
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    bar();
    try { localStorage.setItem("theme", root.dataset.theme); } catch { /* not kept */ }
  });
})();
