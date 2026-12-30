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

  const choose = document.getElementById("shot-choose");
  const forget = document.getElementById("shot-clear");
  function showFolder(folder) {
    document.getElementById("shot-folder").textContent = folder ? folder.name : "your downloads";
    forget.hidden = !folder;
  }
  choose.disabled = !shotFolder.supported;
  const setup = shotFolder.help({ ua: navigator.userAgent, brave: !!navigator.brave,
    touch: navigator.maxTouchPoints, supported: shotFolder.supported });
  document.getElementById("shot-browser").textContent = `Setting it up in ${setup.browser}:`;
  document.getElementById("shot-steps").replaceChildren(...setup.steps.map(
    (step) => Object.assign(document.createElement("li"), { textContent: step })));
  if (setup.copy) {
    // Pages may not link to a browser's own pages, so it has to be pasted.
    const address = document.getElementById("shot-address");
    address.hidden = false;
    address.querySelector("code").textContent = setup.copy;
    address.querySelector("button").onclick = () => navigator.clipboard.writeText(setup.copy)
      .then(() => toast("Address copied"), () => toast("Could not copy it; select it instead"));
  }
  shotFolder.get().then(showFolder);
  choose.onclick = async () => {
    try {
      const folder = await showDirectoryPicker({ id: "screenshots", mode: "readwrite", startIn: "pictures" });
      await shotFolder.set(folder);
      showFolder(folder);
      toast("Screenshot folder saved");
    } catch (error) {
      if (error.name !== "AbortError") toast("Could not use that folder");  // AbortError: cancelled
    }
  };
  forget.onclick = async () => {
    await shotFolder.clear();
    showFolder(null);
    toast("Screenshots will download");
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
