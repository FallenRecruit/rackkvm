"use strict";

(() => {
  const form = document.getElementById("password");
  const say = (text) => { document.getElementById("message").textContent = text; };

  const colour = document.getElementById("colour");
  const quality = document.getElementById("quality");
  const mbit = document.getElementById("mbit");
  const showTarget = () => {
    document.getElementById("mbit-field").hidden = quality.value !== "custom";
  };
  const style = document.getElementById("menu-style");
  const topButton = document.getElementById("top-button");
  async function save(key, value) {
    const response = await fetch("/api/preference", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key, value }),
    });
    toast(response.ok ? "Preference saved" : "Could not save the preference");
    return response.ok;
  }
  style.onchange = async () => {
    if (await save("menu", style.value)) menuStyle(style.value);
  };
  topButton.onchange = () => save("button", topButton.value);
  const lamps = document.getElementById("lamps");
  lamps.onchange = () => save("lamps", lamps.value);
  const bars = document.getElementById("bars");
  bars.onchange = () => save("bars", bars.value);
  const fade = document.getElementById("fade");
  fade.onchange = () => save("fade", fade.value);
  const fps = document.getElementById("fps");
  fps.onchange = () => save("fps", fps.value);
  const still = document.getElementById("still");
  still.onchange = () => save("still", still.value);

  fetch("/api/me").then((r) => r.json()).then((user) => {
    style.value = user.menu;
    topButton.value = user.button;
    lamps.value = user.lamps;
    bars.value = user.bars;
    fade.value = user.fade;
    fps.value = user.fps;
    still.value = user.still;
    colour.value = user.colour;
    quality.value = user.quality;
    mbit.value = user.mbit;
    showTarget();
  });
  quality.onchange = mbit.onchange = async () => {
    showTarget();
    const data = { quality: quality.value };
    if (quality.value === "custom") data.mbit = Number(mbit.value);
    const response = await fetch("/api/quality", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    toast(response.ok ? "Video quality saved" : await response.text());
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
