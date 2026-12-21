/* Control your Company - Android app bridge. Loaded only inside the Android app
   (index.html?app=android). The game engine runs in Pyodide (Python compiled to
   WebAssembly) right here in the page, and api() calls handle() instead of the
   local web server. Saves are kept in the app's storage (IndexedDB). */
'use strict';
(function () {
  const A = window.AndroidApp || null;            // the Java side (updates, quit, links)
  let py = null; let handle = null; let syncing = null; let dirty = false;

  function overlay(text) {
    const a = document.getElementById('app');
    a.innerHTML = `<div class="login" id="boot"><div class="box" style="text-align:center"><div class="logo"><img src="icon.svg" alt="">Control your Company</div><p class="muted">${text}</p><div class="spinner"></div></div></div>`;
  }

  function sync(load) {
    return new Promise((res) => { py.FS.syncfs(!!load, (err) => { if (err) console.error('syncfs', err); res(); }); });
  }
  async function persist() {
    if (!py) return;
    dirty = true;
    if (syncing) return syncing;
    syncing = (async () => { while (dirty) { dirty = false; await sync(false); } syncing = null; })();
    return syncing;
  }

  async function boot() {
    overlay('Starting the game…');
    py = await loadPyodide({ indexURL: '/pyodide/' });
    const files = await (await fetch('/game/files.json', { cache: 'no-store' })).json();
    py.FS.mkdirTree('/game/cyc');
    await Promise.all(files.map(async (f) => {
      const data = new Uint8Array(await (await fetch('/game/' + f, { cache: 'no-store' })).arrayBuffer());
      const dir = ('/game/' + f).split('/').slice(0, -1).join('/');
      py.FS.mkdirTree(dir);
      py.FS.writeFile('/game/' + f, data);
    }));
    py.FS.mkdirTree('/data');
    py.FS.mount(py.FS.filesystems.IDBFS, {}, '/data');
    await sync(true);
    py.runPython('import os, sys\nos.environ["XDG_DATA_HOME"] = "/data"\nsys.path.insert(0, "/game")\nfrom cyc import mobile\nmobile.init(' + (A && A.netConnect ? 'True' : 'None') + ')');
    const mobile = py.pyimport('cyc.mobile');
    handle = mobile.handle;
    window.CYC_BRIDGE.saveNow = async () => { try { mobile.save_now(); } catch (e) {} await persist(); };
    // hosting a multiplayer game: handle what the other players sent
    let lastSave = 0;
    setInterval(() => {
      let busy = false;
      try { busy = mobile.pump(); } catch (e) { console.error(e); }
      if (busy && Date.now() - lastSave > 5000) { lastSave = Date.now(); persist(); }
    }, 200);
  }
  const ready = boot().catch((e) => { overlay('The game could not start: ' + String(e && e.message || e)); throw e; });

  function updateInfo() {
    try { return A ? JSON.parse(A.updateInfo()) : null; } catch (e) { return null; }
  }

  window.CYC_BRIDGE = {
    platform: 'android',
    async request(method, url, body) {
      await ready;
      const [route, q] = url.split('?');
      const query = Object.fromEntries(new URLSearchParams(q || ''));
      if (route === 'update/check') {
        const r = A ? JSON.parse(A.checkUpdate()) : { remote: null, newer: false };
        return r;
      }
      if (route === 'update/install') {
        const r = A ? JSON.parse(A.installUpdate()) : { ok: false, error: 'No app' };
        if (!r.ok) throw new Error(r.error || 'The update could not be installed.');
        await persist();
        setTimeout(() => location.reload(), 600);
        return r;
      }
      if (route === 'quit') {
        try { py.pyimport('cyc.mobile').save_now(); } catch (e) {}
        await persist();
        if (A) setTimeout(() => A.quit(), 200);
        return { ok: true };
      }
      if (route === 'settings' && A && body && 'auto_update' in body) A.setAutoUpdate(!!body.auto_update);
      const r = JSON.parse(handle(method, route, body === undefined ? '' : JSON.stringify(body), JSON.stringify(query)));
      if (method === 'POST') persist();
      if (r.code >= 400) throw new Error(r.data.error || 'Error');
      if (route === 'home') { const u = updateInfo(); if (u) r.data.update = u; }
      return r.data;
    },
    openUrl(u) { if (A) A.openUrl(u); else window.open(u, '_blank'); },
  };

  // the app calls this when a newer version was downloaded in the background
  window.cycUpdated = (version) => {
    const t = document.createElement('div');
    t.className = 'update-note floating';
    t.innerHTML = `Version ${version} is installed. <button class="btn sm primary">Restart now</button>`;
    t.querySelector('button').onclick = async () => { try { await window.CYC_BRIDGE.saveNow(); } catch (e) {} location.reload(); };
    document.body.appendChild(t);
  };
  window.cycApkUpdate = (info) => {
    const t = document.createElement('div');
    t.className = 'update-note floating';
    // The game updates by itself (its version is on the start screen); this is about the app around it.
    // (Older apps pass app.json's versionName, which was a game version number: it is not shown.)
    t.innerHTML = `Your game is up to date. A new build of the Android app itself is available, with multiplayer and other improvements.
      <div class="flex" style="margin-top:6px"><button class="btn sm primary" data-a="dl">Download the app</button><button class="btn sm" data-a="later">Later</button></div>`;
    t.querySelector('[data-a=dl]').onclick = () => window.CYC_BRIDGE.openUrl(info.url);
    t.querySelector('[data-a=later]').onclick = () => t.remove();
    document.body.appendChild(t);
  };
  document.addEventListener('visibilitychange', () => { if (document.hidden && window.CYC_BRIDGE.saveNow) window.CYC_BRIDGE.saveNow(); });
})();
