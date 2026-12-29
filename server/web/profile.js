"use strict";

(() => {
  const form = document.getElementById("password");
  const say = (text) => { document.getElementById("message").textContent = text; };

  form.onsubmit = async (e) => {
    e.preventDefault();
    const { current, password, again } = Object.fromEntries(new FormData(form));
    if (password !== again) { say("The new passwords do not match."); return; }
    say("Working…");
    const response = await fetch("/api/password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current, password }),
    });
    if (response.ok) {
      form.reset();
      say("");
      toast("Password changed");
    } else {
      say(await response.text());
    }
  };
})();
