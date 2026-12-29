"use strict";

// Login, first-run setup, forgotten password and new password pages.
const message = document.getElementById("message");
const say = (text) => { message.textContent = text; };

if (document.querySelector('form[action="/login"]')) {
  if (location.search === "?failed") say("Wrong email or password.");
  fetch("/api/setup").then((r) => r.json()).then((s) => {
    if (s.needed) location.replace("/setup.html");
  });
}

function handle(id, url, done, prepare = (data) => data) {
  const form = document.getElementById(id);
  if (!form) return;
  form.onsubmit = async (e) => {
    e.preventDefault();
    let data = Object.fromEntries(new FormData(form));
    data = prepare(data);
    if (!data) return;
    say("Working…");
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    if (response.ok) done(form);
    else say(await response.text());
  };
}

handle("setup", "/api/setup", () => { location.href = "/"; });
handle("forgot", "/api/forgot", () =>
  say("If that address has an account, a link is on its way."));
handle("reset", "/api/reset", (form) => {
  form.reset();
  history.replaceState(null, "", location.pathname);
  say("Saved. You can log in now.");
}, ({ password, again }) => {
  if (password !== again) { say("The passwords do not match."); return null; }
  return { token: location.hash.slice(1), password };
});
