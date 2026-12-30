"use strict";

// The folder screenshots are saved to, if one was chosen. It stays in this browser:
// the folder only exists on this computer, and a page is only ever given a handle
// to it, never its path. Without one, screenshots are ordinary downloads.
window.shotFolder = (() => {
  // Chrome and Edge have this; Brave only when switched on, Firefox and Safari not.
  const supported = "showDirectoryPicker" in window;

  // Handles cannot go in localStorage, but IndexedDB keeps them.
  function store(mode, action) {
    return new Promise((resolve, reject) => {
      const open = indexedDB.open("screenshots", 1);
      open.onupgradeneeded = () => open.result.createObjectStore("folder");
      open.onerror = () => reject(open.error);
      open.onsuccess = () => {
        const db = open.result;
        const transaction = db.transaction("folder", mode);
        const request = action(transaction.objectStore("folder"));
        transaction.oncomplete = () => { db.close(); resolve(request.result); };
        transaction.onerror = transaction.onabort = () => { db.close(); reject(transaction.error); };
      };
    });
  }

  async function get() {
    try {
      return await store("readonly", (s) => s.get("chosen")) ?? null;
    } catch {
      return null;
    }
  }

  // May ask the person, so call it straight from a click.
  async function allowed(folder) {
    const mode = { mode: "readwrite" };
    return await folder.queryPermission(mode) === "granted"
      || await folder.requestPermission(mode) === "granted";
  }

  async function exists(folder, name) {
    try {
      await folder.getFileHandle(name);
      return true;
    } catch (error) {
      if (error.name === "NotFoundError") return false;
      throw error;
    }
  }

  // Never over an earlier picture, such as two taken in the same second. One at a
  // time, or two presses at once would both find the same name free.
  let queue = Promise.resolve();
  function save(folder, base, blob) {
    const saved = queue.then(() => write(folder, base, blob));
    queue = saved.catch(() => {});
    return saved;
  }

  async function write(folder, base, blob) {
    let name = `${base}.jpg`;
    for (let n = 2; await exists(folder, name); n++) name = `${base}-${n}.jpg`;
    const file = await (await folder.getFileHandle(name, { create: true })).createWritable();
    await file.write(blob);
    await file.close();
    return name;
  }

  // What to do in this browser. Only used to word the instructions: what actually
  // works is decided by `supported`.
  function help({ ua, brave, touch, supported }) {
    const downloads = (browser, steps) => ({ browser, steps: [...steps,
      "Screenshots, and your other downloads, then go to that folder."] });
    // Every browser on iPhone and iPad is Safari underneath. iPads claim to be Macs.
    if (/iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && touch > 1)) {
      return downloads("iPhone or iPad", ["Open the Settings app, then Apps, Safari, Downloads.",
        "Choose where downloaded files are kept."]);
    }
    const chromium = /Chrome\//.test(ua);
    const name = brave ? "Brave" : /Edg(A)?\//.test(ua) ? "Edge" : /Firefox\//.test(ua) ? "Firefox"
      : /OPR\//.test(ua) ? "Opera" : chromium ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "this browser";
    if (supported) {
      return { browser: name, steps: ["Press Choose folder and pick one. System folders are refused.",
        "Say yes when the browser asks to view and save files there.",
        "If it asks again after a restart, choose to allow it on every visit."] };
    }
    if (/Android/.test(ua)) {
      return downloads(`${name} on Android`, ["Folders cannot be picked from a web page here.",
        "Open the browser's menu, then Settings, Downloads, and set the download location."]);
    }
    if (brave) {
      return { browser: name, copy: "brave://flags/#file-system-access-api", steps: [
        "Copy the address below into the address bar and press Enter.",
        "Set File System Access API to Enabled, then press Relaunch.",
        "Come back to this page and press Choose folder."] };
    }
    if (name === "Firefox") {
      return downloads(name, ["Firefox cannot save into a folder picked by a web page.",
        "Open Settings, General, and find Downloads under Files and Applications.",
        "Choose the folder under Save files to, and turn off asking where to save each file."]);
    }
    if (name === "Safari") {
      return downloads(name, ["Safari cannot save into a folder picked by a web page.",
        "Open Safari, Settings, General.",
        "Choose the folder under File download location."]);
    }
    return downloads(name, ["This browser cannot save into a folder picked by a web page.",
      "Open its settings and change the download folder, or use Chrome or Edge on a computer."]);
  }

  return {
    help,
    supported,
    get,
    allowed,
    save,
    set: (folder) => store("readwrite", (s) => s.put(folder, "chosen")),
    clear: () => store("readwrite", (s) => s.delete("chosen")),
  };
})();
