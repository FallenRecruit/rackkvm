"use strict";

(() => {
  const form = document.getElementById("password");
  const say = (text) => { document.getElementById("message").textContent = text; };

  const colour = document.getElementById("colour");
  const quality = document.getElementById("quality");
  fetch("/api/me").then((r) => r.json()).then((user) => {
    colour.value = user.colour;
    quality.value = user.quality;
  });
  quality.onchange = async () => {
    const response = await fetch("/api/quality", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ quality: quality.value }),
    });
    toast(response.ok ? "Video quality saved" : "Could not save the quality");
  };
  colour.onchange = async () => {
    const response = await fetch("/api/colour", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ colour: colour.value }),
    });
    toast(response.ok ? "Pointer colour saved" : "Could not save the colour");
  };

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
