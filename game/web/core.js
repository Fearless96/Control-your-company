/* Control your Company - core: helpers, server calls, start screen, shell and router.
   The look and the way pages work follow FieldPlan. Every button sends an ordinary
   game command, exactly what you could type in the command line at the top. */
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
const KEY = (() => { const k = new URLSearchParams(location.search).get('k'); if (k) { try { sessionStorage.setItem('cyc-k', k); } catch (e) {} return k; } try { return sessionStorage.getItem('cyc-k'); } catch (e) { return null; } })();

let S = null;          // snapshot of the game for this player
let ST = null;         // catalogues and the country (static)
let SESSION = null;    // {kind, host, save}
let NOTES = [];        // messages from the game (day reports, news, chat)
let SEQ = 0;
let UNSEEN = 0;
const CONSOLE = [];
const co = () => (S ? S.company : null);
const PREF = { get: (k, d) => { try { const v = localStorage.getItem('cyc-' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
               set: (k, v) => { try { localStorage.setItem('cyc-' + k, JSON.stringify(v)); } catch (e) {} } };

// ---------------------------------------------------------------- server
async function api(method, url, body) {
  if (window.CYC_BRIDGE) return window.CYC_BRIDGE.request(method, url, body);   // Android app
  const init = { method, headers: { 'X-Token': KEY || '' } };
  if (body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(body); }
  let res;
  try { res = await fetch('/api/' + url, init); } catch (e) { throw new Error('The game is not running any more. Start it again from the menu or desktop.'); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}
api.get = (u) => api('GET', u);
api.post = (u, b) => api('POST', u, b || {});

function takeNotes(list) {
  for (const n of list || []) {
    if (n.n > SEQ) { NOTES.push(n); SEQ = n.n; UNSEEN++; }
  }
  NOTES = NOTES.slice(-300);
}

const isError = (out) => /^\x01red\x02/.test(out || '');
const plain = (t) => String(t || '').replace(/\x01[^\x02]*\x02/g, '').replace(/\x03/g, '');

/* Run one or more game commands. opts.show: 'toast' (default), 'modal', 'none'. */
async function run(lines, opts = {}) {
  if (typeof lines === 'string') lines = [lines];
  const before = SEQ;
  let r;
  try { r = await api.post('cmd', { lines }); }
  catch (e) { fail(e); return null; }
  for (const l of lines) CONSOLE.push({ cmd: l });
  if (r.out) CONSOLE.push({ out: r.out });
  if (r.state) S = r.state;
  if (r.session) SESSION = r.session;
  takeNotes(r.notes);
  const fresh = NOTES.filter((n) => n.n > before);
  const show = opts.show || 'toast';
  if (r.out && show === 'errors') { if (isError(r.out)) toast(plain(r.out), 'error'); }
  else if (r.out && show === 'modal') showText(opts.title || lines.join(' ; '), r.out);
  else if (r.out && show === 'toast') {
    const first = plain(r.out).trim();
    if (first.length > 220 || first.split('\n').length > 3) showText(opts.title || lines[0], r.out);
    else toast(first, isError(r.out) ? 'error' : 'ok');
  }
  if (opts.after) opts.after(r);
  render();
  if (fresh.length && opts.report !== false) showReport(fresh);
  return r;
}

async function refresh() {
  try { const r = await api.get('state'); S = r.state; SESSION = r.session; render(); }
  catch (e) { fail(e); }
}

// ---------------------------------------------------------------- formatting
function gt(text) {
  // game text with colour markers -> HTML
  let out = '', depth = 0;
  const parts = String(text ?? '').split(/(\x01[^\x02]*\x02|\x03)/);
  for (const p of parts) {
    if (p.startsWith('\x01')) { const st = p.slice(1, -1).split(','); out += '<span class="' + st.map((s) => 't-' + s).join(' ') + '">'; depth++; }
    else if (p === '\x03') { if (depth) { out += '</span>'; depth--; } }
    else out += esc(p);
  }
  return out + '</span>'.repeat(depth);
}
const money = (v) => (v == null || isNaN(v) ? '-' : (v < 0 ? '-' : '') + '€' + Math.abs(Math.round(v)).toLocaleString('en-GB'));
const money2 = (v) => (v == null || isNaN(v) ? '-' : (v < 0 ? '-' : '') + '€' + Math.abs(v).toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const START = Date.UTC(2027, 0, 4);
const dayDate = (d) => new Date(START + d * 864e5);
const WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function fmtDay(d, long) { if (d == null) return '-'; const x = dayDate(d); return (long ? WD[x.getUTCDay()] + ' ' : '') + x.getUTCDate() + ' ' + MON[x.getUTCMonth()] + (long ? ' ' + x.getUTCFullYear() : ''); }
// European notation dd-mm-yyyy for date fields (the browser's own date field follows the computer's language)
const euDate = (iso) => (iso && /^\d{4}-\d{2}-\d{2}$/.test(iso) ? iso.slice(8, 10) + '-' + iso.slice(5, 7) + '-' + iso.slice(0, 4) : '');
function euToIso(t) {
  const m = String(t || '').trim().match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})$/); if (!m) return null;
  const y = m[3].length === 2 ? 2000 + +m[3] : +m[3]; const dt = new Date(Date.UTC(y, +m[2] - 1, +m[1]));
  if (dt.getUTCMonth() !== +m[2] - 1 || dt.getUTCDate() !== +m[1]) return null;
  return dt.toISOString().slice(0, 10);
}
function euDateField(inp) {
  if (inp.dataset.eu) return; inp.dataset.eu = '1';
  const wrap = document.createElement('div'); wrap.className = 'eu-date';
  const txt = document.createElement('input'); txt.type = 'text'; txt.placeholder = 'dd-mm-yyyy'; txt.inputMode = 'numeric'; txt.autocomplete = 'off';
  txt.value = euDate(inp.value); txt.disabled = inp.disabled;
  const btn = document.createElement('button'); btn.type = 'button'; btn.className = 'btn sm eu-pick'; btn.textContent = '📅'; btn.title = 'Pick a date'; btn.disabled = inp.disabled;
  inp.parentNode.insertBefore(wrap, inp); wrap.appendChild(txt); wrap.appendChild(btn); wrap.appendChild(inp);
  inp.classList.add('eu-native'); inp.tabIndex = -1;
  const fire = () => { inp.dispatchEvent(new Event('input', { bubbles: true })); inp.dispatchEvent(new Event('change', { bubbles: true })); };
  const fromText = (final) => { const iso = euToIso(txt.value); txt.classList.toggle('bad', !!txt.value && !iso); if (iso && iso !== inp.value) { inp.value = iso; fire(); } if (final && iso) txt.value = euDate(iso); };
  txt.addEventListener('input', () => fromText(false)); txt.addEventListener('change', () => fromText(true)); txt.addEventListener('blur', () => fromText(true));
  txt.addEventListener('keydown', (e) => { if (e.key === 'Enter') fromText(true); });
  const fromNative = () => { txt.value = euDate(inp.value); txt.classList.remove('bad'); };
  inp.addEventListener('input', fromNative); inp.addEventListener('change', fromNative);
  btn.onclick = () => { try { inp.showPicker(); } catch (e) { inp.focus(); inp.click(); } };
}
new MutationObserver(() => { document.querySelectorAll('input[type=date]:not([data-eu])').forEach(euDateField); }).observe(document.documentElement, { childList: true, subtree: true });
const isoDay = (d) => dayDate(d).toISOString().slice(0, 10);
const dayFromIso = (s) => Math.round((Date.parse(s + 'T00:00:00Z') - START) / 864e5);
const isWeekend = (d) => [0, 6].includes(dayDate(d).getUTCDay());
// phone layout (the same width as the phone rules in app.css); turning the phone re-lays out the page
const PHONE_MQ = matchMedia('(max-width: 700px)');
const isPhone = () => PHONE_MQ.matches;
PHONE_MQ.addEventListener('change', () => { if (typeof S !== 'undefined' && S && document.querySelector('.shell')) render(); });
function workdays(from, n) { const out = []; let d = from; while (out.length < n) { if (!isWeekend(d)) out.push(d); d++; } return out; }
const badge = (st, label) => `<span class="badge ${esc(String(st).replace(/\s.*/, ''))}">${esc(label || String(st).replace(/_/g, ' '))}</span>`;
const stars = (n) => '<span class="stars" title="skill ' + Math.round(n) + ' of 5">' + '★'.repeat(Math.max(0, Math.round(n))) + '<span style="opacity:.25">' + '★'.repeat(Math.max(0, 5 - Math.round(n))) + '</span></span>';
function meter(v, max = 100) { const p = Math.max(0, Math.min(100, (v / max) * 100)); return `<div class="meter ${p < 35 ? 'low' : p < 60 ? 'mid' : ''}" title="${Math.round(v)}"><i style="width:${p}%"></i></div>`; }
const jobName = (j) => (ST.jobs[j] ? ST.jobs[j].name : j);
const fieldName = (f) => (ST.fields[f] ? ST.fields[f].name : f);
const cust = (id) => (co() && co().customers[id]) || { name: '?', city: '?', street: '', contact: '', email: '', phone: '' };
const emp = (id) => (co() && co().employees[id]) || { name: id };
const prod = (id) => (id && S.world.products[id]) || null;
const sortBy = (arr, f) => arr.slice().sort((a, b) => (f(a) > f(b) ? 1 : f(a) < f(b) ? -1 : 0));
const idNum = (id) => parseInt(String(id).replace(/\D/g, ''), 10) || 0;
const vals = (o) => Object.values(o || {});

function table(cols, rows, opts = {}) {
  if (!rows.length) return `<div class="empty">${esc(opts.empty || 'Nothing here yet.')}</div>`;
  // A header lines up with its column: right-aligned when the cells below it are.
  const right = cols.map(() => null);
  const tpl = document.createElement('template'); tpl.innerHTML = `<table><tbody>${rows.join('')}</tbody></table>`;
  tpl.content.querySelectorAll('tbody tr').forEach((row) => {
    [...row.children].forEach((td, i) => {
      if (i >= right.length || !td.textContent.trim()) return;
      const r = td.classList.contains('r');
      right[i] = right[i] === null ? r : right[i] && r;
    });
  });
  return `<table class="list"><thead><tr>${cols.map((c, i) => `<th${right[i] ? ' class="r"' : ''}>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>`;
}
const tr = (cells, href) => `<tr${href ? ` class="click" data-href="${esc(href)}"` : ''}>${cells.map((c) => (typeof c === 'object' && c && 'r' in c ? `<td class="r nowrap">${c.r}</td>` : `<td>${c ?? ''}</td>`)).join('')}</tr>`;

// ---------------------------------------------------------------- modal / toast
function toast(msg, type = '') {
  const t = document.createElement('div'); t.className = 'toast ' + type; t.textContent = msg;
  $('#toast-root').appendChild(t); setTimeout(() => t.remove(), type === 'error' ? 6000 : 3200);
}
const fail = (e) => toast(e && e.message ? e.message : String(e), 'error');
function modal({ title, body, wide, buttons = [], onOpen }) {
  const bg = document.createElement('div'); bg.className = 'modal-bg';
  bg.innerHTML = `<div class="modal ${wide ? 'wide' : ''}"><div class="mh"><h2>${esc(title)}</h2><button class="x" data-x>&times;</button></div>
    <div class="mb">${body}</div>${buttons.length ? `<div class="mf">${buttons.map((b, i) => `<button class="btn ${b.cls || ''}" data-b="${i}">${esc(b.label)}</button>`).join('')}</div>` : ''}</div>`;
  const close = () => { bg.remove(); document.removeEventListener('keydown', onKey); };
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  document.addEventListener('keydown', onKey);
  bg.addEventListener('mousedown', (e) => { if (e.target === bg) close(); });
  $('[data-x]', bg).onclick = close;
  buttons.forEach((b, i) => { $(`[data-b="${i}"]`, bg).onclick = async (ev) => { ev.target.disabled = true; try { await (b.onClick ? b.onClick(close, bg) : close()); } catch (e) { fail(e); } finally { ev.target.disabled = false; } }; });
  $('#modal-root').appendChild(bg);
  if (onOpen) onOpen(bg);
  setTimeout(() => { const f = $('.mb input:not([type=hidden]):not([type=checkbox]), .mb select, .mb textarea', bg); if (f) f.focus(); }, 30);
  bg.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.tagName === 'INPUT' && buttons.length) { const last = $$('.mf .btn', bg).pop(); if (last) last.click(); } });
  return { el: bg, close };
}
function showText(title, text) { return modal({ title, wide: true, body: `<pre class="gt">${gt(text)}</pre>`, buttons: [{ label: 'Close' }] }); }
/* A small form; fields: [{name,label,type,value,options:[[v,l]],min,step,wide,help}] -> resolves with values or null */
function form(title, fields, okLabel = 'OK', intro = '', opts = {}) {
  return new Promise((resolve) => {
    let done = false;
    const body = (intro ? `<p class="muted">${intro}</p>` : '') + '<div class="form-grid">' + fields.map((f) => {
      const v = f.value ?? '';
      let input;
      if (f.type === 'select') input = `<select name="${f.name}">${f.options.map(([k, l]) => `<option value="${esc(k)}" ${String(k) === String(v) ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
      else if (f.type === 'textarea') input = `<textarea name="${f.name}">${esc(v)}</textarea>`;
      else input = `<input name="${f.name}" type="${f.type || 'text'}" value="${esc(v)}" ${f.min != null ? `min="${f.min}"` : ''} ${f.step ? `step="${f.step}"` : ''} ${f.placeholder ? `placeholder="${esc(f.placeholder)}"` : ''}>`;
      return `<label class="f ${f.wide ? 'wide' : ''}"><span>${esc(f.label)}</span>${input}${f.help ? `<div class="small muted">${f.help}</div>` : ''}</label>`;
    }).join('') + '</div>';
    const m = modal({ title, body, buttons: [{ label: 'Cancel', onClick: (c) => { done = true; c(); resolve(null); } },
      { label: okLabel, cls: 'primary', onClick: (c, bg) => { const o = {}; $$('[name]', bg).forEach((el) => { o[el.name] = el.value; }); done = true; c(); resolve(o); } }] });
    if (opts.onOpen) opts.onOpen(m.el);
    const obs = new MutationObserver(() => { if (!document.body.contains(m.el)) { obs.disconnect(); if (!done) resolve(null); } });
    obs.observe($('#modal-root'), { childList: true });
  });
}
function confirmBox(msg, okLabel = 'OK', cls = 'primary') {
  return new Promise((resolve) => {
    let done = false;
    const m = modal({ title: 'Confirm', body: `<p>${esc(msg)}</p>`, buttons: [{ label: 'Cancel', onClick: (c) => { done = true; c(); resolve(false); } }, { label: okLabel, cls, onClick: (c) => { done = true; c(); resolve(true); } }] });
    const obs = new MutationObserver(() => { if (!document.body.contains(m.el)) { obs.disconnect(); if (!done) resolve(false); } });
    obs.observe($('#modal-root'), { childList: true });
  });
}
function showReport(fresh) {
  UNSEEN = 0;
  const big = fresh.filter((n) => plain(n.text).length > 40);
  if (!big.length) { fresh.forEach((n) => toast(plain(n.text).slice(0, 200))); return; }
  if (!PREF.get('show-report', true)) { toast('New report - see the dashboard'); return; }
  modal({ title: 'Report ' + (S ? fmtDay(S.day, true) : ''), wide: true,
    body: big.map((n) => `<pre class="gt" style="margin-bottom:12px">${gt(n.text)}</pre>`).join('') +
      `<label class="check small muted" style="margin-top:8px"><input type="checkbox" id="repPref" ${PREF.get('show-report', true) ? 'checked' : ''}> Show this report after every day</label>`,
    buttons: [{ label: 'Close' }], onOpen: (bg) => { $('#repPref', bg).onchange = (e) => PREF.set('show-report', e.target.checked); } });
}

// ---------------------------------------------------------------- theme
function applyTheme(t) { document.documentElement.dataset.theme = (t === 'dark' || (t === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)) ? 'dark' : 'light'; }
const themeSelect = () => { const t = PREF.get('theme', 'system'); return `<select class="topbar-theme" id="themeSel" title="Light / dark">${[['system', 'Auto'], ['light', 'Light'], ['dark', 'Dark']].map(([k, l]) => `<option value="${k}" ${t === k ? 'selected' : ''}>${l}</option>`).join('')}</select>`; };

// ---------------------------------------------------------------- start screen
let HOME = null;
// heartbeat: keeps the game running on every screen, the menu included
setInterval(() => { if (KEY) api.get('ping').catch(() => {}); }, 30000);
window.addEventListener('pagehide', () => { try { fetch('/api/bye', { method: 'POST', keepalive: true, headers: { 'X-Token': KEY || '', 'Content-Type': 'application/json' }, body: '{}' }); } catch (e) { /* closing anyway */ } });
async function renderHome(tab) {
  try { HOME = await api.get('home'); } catch (e) { $('#app').innerHTML = `<div class="login"><div class="box"><div class="logo">Control your Company</div><p>${esc(e.message)}</p></div></div>`; return; }
  if (HOME.session) return enterGame();
  tab = tab || (HOME.saves.length ? 'load' : 'new');
  const st = HOME.settings;
  const phone = HOME.platform === 'android' && !HOME.multiplayer;     // an old Android app without networking
  const tabs = [['new', 'New game'], ['load', 'Load'], ['host', 'Host multiplayer'], ['join', 'Join'], ['settings', 'Settings']].filter(([k]) => !phone || !['host', 'join'].includes(k));
  if (phone && ['host', 'join'].includes(tab)) tab = 'new';
  const fieldOpts = Object.entries(HOME.fields).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('');
  const cityOpts = HOME.cities.map((c) => `<option ${c === HOME.default_city ? 'selected' : ''}>${esc(c)}</option>`).join('');
  const singleSaves = HOME.saves.filter((s) => !s.name.startsWith('mp_'));
  const mpSaves = HOME.saves.filter((s) => s.name.startsWith('mp_'));
  let body = '';
  if (tab === 'new') body = `<label class="f"><span>Your name</span><input name="name" value="${esc(st.player_name || '')}"></label>
      <label class="f"><span>Company name</span><input name="company" placeholder="e.g. Brightline Installations"></label>
      <div class="grid2"><label class="f"><span>Start in field</span><select name="field">${fieldOpts}</select></label><label class="f"><span>Home city</span><select name="city">${cityOpts}</select></label></div>
      <p class="small muted">You start with a certified technician, an apprentice, a compact van, basic tools and €50,000 in the Republic of Kaldoria.</p>
      <button class="btn primary lg" style="width:100%" data-go="new">Found company &amp; start</button>`;
  if (tab === 'load') body = (singleSaves.length ? singleSaves.map((s) => `<div class="save-row" data-load="${esc(s.name)}"><b class="grow">${esc(s.name)}</b><span class="small muted">${esc(s.time)}</span>${s.back ? `<button class="btn sm" data-back="${esc(s.name)}" title="Go back to the end of the previous game day">⟲ 1 day back</button>` : ''}<button class="btn sm primary">Play</button></div>`).join('') : '<div class="empty">No saved games yet.</div>');
  if (tab === 'host') body = `<label class="f"><span>Your name</span><input name="name" value="${esc(st.player_name || '')}"></label>
      <div class="grid2"><label class="f"><span>New game name</span><input name="game" placeholder="friday_night"></label><label class="f"><span>Port</span><input name="port" value="${esc(st.port || 47474)}"></label></div>
      ${mpSaves.length ? `<label class="f"><span>…or continue a saved multiplayer game</span><select name="save"><option value="">(new game)</option>${mpSaves.map((s) => `<option>${esc(s.name)}</option>`).join('')}</select></label>` : ''}
      ${mpSaves.some((s) => s.back) ? `<div class="flex small" style="margin:-4px 0 10px;flex-wrap:wrap"><span class="muted">Roll a multiplayer game back one day:</span>${mpSaves.filter((s) => s.back).map((s) => `<button class="btn sm" data-back="${esc(s.name)}">⟲ ${esc(s.name)}</button>`).join('')}</div>` : ''}
      <p class="small muted">Up to 4 players, on phones and computers. Friends on your network find the game automatically (your address: <b>${esc(HOME.lan_ip)}</b>). Over the internet: forward TCP port ${esc(st.port || 47474)} or use Tailscale / ZeroTier / Radmin VPN.${HOME.platform === 'android' ? ' Keep the app open while you host: the game runs on your phone.' : ''}</p>
      <button class="btn primary lg" style="width:100%" data-go="host">Open lobby</button>`;
  if (tab === 'join') body = `<label class="f"><span>Your name</span><input name="name" value="${esc(st.player_name || '')}"></label>
      <div id="found" class="small muted" style="margin-bottom:10px">Searching your network…</div>
      <div class="grid2"><label class="f"><span>Host address</span><input name="host" value="${esc(st.last_host || '')}" placeholder="192.168.1.20"></label><label class="f"><span>Port</span><input name="port" value="${esc(st.port || 47474)}"></label></div>
      <button class="btn primary lg" style="width:100%" data-go="join">Join game</button>`;
  if (tab === 'settings') body = `<label class="check"><input type="checkbox" name="auto_update" ${st.auto_update ? 'checked' : ''}> Update automatically when the game starts</label>
      ${phone ? '<p class="small muted" style="margin-top:10px">Multiplayer needs the newest version of the app (see the update note).</p>' : `<label class="f" style="margin-top:10px"><span>Default multiplayer port</span><input name="port" value="${esc(st.port || 47474)}"></label>`}
      <div class="flex"><button class="btn primary" data-go="settings">Save settings</button><button class="btn" data-go="check">Check for updates</button></div><div id="updres" class="small muted" style="margin-top:8px"></div>`;
  const upd = HOME.update && HOME.update.newer ? `<div class="update-note">Version ${esc(HOME.update.remote)} is available (you have ${esc(HOME.version)}). <button class="btn sm primary" data-go="install">Install now</button></div>` : '';
  $('#app').innerHTML = `<div class="login"><div class="box wide">
      <div class="logo"><img src="icon.svg" alt="">Control your Company</div><div class="tagline">Run a technical installation company · version ${esc(HOME.version)}</div>
      ${upd}<div class="tabs">${tabs.map(([k, l]) => `<a data-tab="${k}" class="${k === tab ? 'active' : ''}">${l}</a>`).join('')}</div>
      <div id="homeBody">${body}</div>
      <div class="flex" style="margin-top:16px"><span class="grow"></span><button class="btn sm" data-go="quit">Quit game</button></div></div></div>`;
  $$('[data-tab]').forEach((a) => { a.onclick = () => renderHome(a.dataset.tab); });
  $$('[data-load]').forEach((r) => { r.onclick = () => homeAction('load', { save: r.dataset.load }); });
  $$('[data-back]').forEach((b) => { b.onclick = async (e) => {
    e.stopPropagation();
    if (!(await confirmBox(`Roll "${b.dataset.back}" back one game day? Everything after the end of the previous day is lost.`))) return;
    try { const r = await api.post('rollback', { save: b.dataset.back }); toast(`Back at ${r.day}.`); HOME = await api.get('home'); renderHome('load'); } catch (err) { toast(err.message || String(err), 'error'); }
  }; });
  $$('[data-go]').forEach((b) => { b.onclick = () => { const o = {}; $$('#homeBody [name]').forEach((el) => { o[el.name] = el.type === 'checkbox' ? el.checked : el.value; }); homeAction(b.dataset.go, o, b); }; });
  if (tab === 'join') {
    api.get('discover').then((r) => {
      const el = $('#found'); if (!el) return;
      el.innerHTML = r.games.length ? 'Games on your network: ' + r.games.map((g, i) => `<button class="btn sm" data-g="${i}">${esc(g.name)} (${g.players}/4, v${esc(g.version)})</button>`).join(' ') : 'No games found on your network. Enter the host address.';
      $$('[data-g]', el).forEach((b) => { b.onclick = () => { const g = r.games[+b.dataset.g]; $('[name=host]').value = g.ip; $('[name=port]').value = g.port; }; });
    }).catch(() => {});
  }
}
async function homeAction(what, o, btn) {
  try {
    if (btn) btn.disabled = true;
    if (what === 'quit') { await api.post('quit'); document.body.innerHTML = '<div class="login"><div class="box"><div class="logo">Control your Company</div><p>The game was saved and closed. You can close this window.</p></div></div>'; setTimeout(() => window.close(), 400); return; }
    if (what === 'settings') { await api.post('settings', { auto_update: o.auto_update, port: o.port }); toast('Settings saved', 'ok'); return; }
    if (what === 'check') { const r = await api.get('update/check'); $('#updres').textContent = r.remote == null ? 'Could not reach GitHub.' : r.newer ? `Version ${r.remote} is available.` : `You have the latest version.`; if (r.newer) renderHome('settings'); return; }
    if (what === 'install') { toast('Downloading the update…'); await api.post('update/install'); document.body.innerHTML = `<div class="login"><div class="box"><p>${HOME.platform === 'android' ? 'Updated. The game restarts…' : 'Updated. The game restarts - this window can be closed.'}</p></div></div>`; return; }
    await api.post(what, o);
    await enterGame();
  } catch (e) { fail(e); } finally { if (btn) btn.disabled = false; }
}

// ---------------------------------------------------------------- game shell
let POLL = null;
async function enterGame() {
  if (!ST) ST = await api.get('static');
  const r = await api.get('state');
  S = r.state; SESSION = r.session;
  NOTES = []; SEQ = 0; UNSEEN = 0;
  const n = await api.get('notes?since=0'); takeNotes(n.notes); UNSEEN = 0;
  $('#app').innerHTML = '';
  if (!location.hash || location.hash === '#') location.hash = '#/';
  render();
  if (POLL) clearInterval(POLL);
  let tick = 0;
  POLL = setInterval(async () => {
    tick++;
    try {
      const r2 = await api.get('notes?since=' + SEQ);
      const before = SEQ; takeNotes(r2.notes); SESSION = r2.session;
      if (SESSION && SESSION.alive === false) { toast('Disconnected from the host.', 'error'); }
      const fresh = NOTES.filter((x) => x.n > before);
      if (fresh.length || (SESSION && SESSION.kind === 'multi' && tick % 4 === 0)) {
        const day = S && S.day;
        const r3 = await api.get('state'); S = r3.state; render();
        if (fresh.length) { if (S.day !== day) showReport(fresh); else fresh.forEach((x) => toast(plain(x.text).slice(0, 180))); }
      }
    } catch (e) { /* the server may be busy; try again */ }
  }, 2500);
}

const NAV = [
  { sec: 'Overview' }, { href: '#/', ico: '▦', label: 'Dashboard' }, { href: '#/mail', ico: '✉', label: 'Mail', badge: () => vals(co().inbox).filter((m) => !m.read).length },
  { sec: 'Sales' }, { href: '#/requests', ico: '☎', label: 'Requests', badge: () => vals(co().requests).filter((r) => r.status === 'open').length, amber: true },
  { href: '#/calcs', ico: '∑', label: 'Calculations' }, { href: '#/quotes', ico: '❝', label: 'Quotes', badge: () => vals(co().quotes).filter((q) => ['countered', 'late'].includes(q.status)).length },
  { href: '#/customers', ico: '☺', label: 'Customers' },
  { sec: 'Work' }, { href: '#/wo', ico: '🛠', label: 'Work orders' }, { href: '#/planning', ico: '▤', label: 'Planning board' }, { href: '#/purchasing', ico: '🛒', label: 'Purchasing' }, { href: '#/stock', ico: '▣', label: 'Stock room', badge: () => (co()._stock || []).filter((r) => r.short > 0).length, amber: true }, { href: '#/workshop', ico: '⚙', label: 'Workshop' },
  { sec: 'Company' }, { href: '#/staff', ico: '👥', label: 'Staff' }, { href: '#/fields', ico: '⑂', label: 'Technical fields' }, { href: '#/assets', ico: '🚐', label: 'Vehicles & tools' }, { href: '#/contracts', ico: '✍', label: 'Contracts & suppliers' },
  { sec: 'Finance' }, { href: '#/finance', ico: '€', label: 'Finance' }, { href: '#/bank', ico: '🏦', label: 'Bank & loans' }, { href: '#/taxes', ico: '§', label: 'Taxes', badge: () => vals(co().tax.returns).filter((x) => x.status === 'open' && x.deadline <= S.day + 14).length },
  { sec: 'World' }, { href: '#/map', ico: '🗺', label: 'Map of Kaldoria' }, { href: '#/news', ico: '📰', label: 'News & regulations' }, { href: '#/market', ico: '🏢', label: 'Group & market' }, { href: '#/tenders', ico: '📋', label: 'Tenders' }, { href: '#/players', ico: '🏆', label: 'Players' },
  { sec: 'Tools' }, { href: '#/console', ico: '›_', label: 'Command line' }, { href: '#/help', ico: '?', label: 'Guide & help' },
];

function renderShell() {
  const c = co();
  const group = S.group.length > 1 ? `<select class="co-select" id="coSel">${S.group.map((g) => `<option value="${g.id}" ${g.active ? 'selected' : ''}>${esc(g.name)}</option>`).join('')}</select>` : `<span style="font-weight:600">${esc(c ? c.name : '')}</span>`;
  const multi = S.mode === 'multi';
  $('#app').innerHTML = `<div class="shell">
    <header class="topbar"><button class="menu-btn" id="menuBtn">☰</button>
      <div class="brand"><span class="logo-mark">CyC</span>Control your Company</div>
      <div class="cmdline"><input id="cmdIn" placeholder="Type a command, e.g. quote R1 3500 (Enter)" autocomplete="off" spellcheck="false"></div>
      <div class="user">${group}
        <span class="cashchip ${c && c.cash < 0 ? 'neg' : ''}" title="Cash">${c ? money(c.cash) : ''}</span>
        <div class="daybox"><b>${esc(fmtDay(S.day, true)).replace(/^(\S+ )(.*?)( \d{4})$/, '<span class="wd">$1</span>$2<span class="yr">$3</span>')}</b><span>${esc(S.player)}${multi ? ' · multiplayer' : ''}</span></div>
        <button class="btn end" id="endBtn" title="Finish the day (work happens, customers answer)">${multi && S.ready ? '✓<span class="lbl"> Ready</span>' : '▶<span class="lbl"> End day</span>'}</button>
        <button class="btn ghost" id="jumpBtn" title="Skip ahead to the next moment that needs you">⏭<span class="lbl"> Jump</span></button>
        ${themeSelect()}
        <button class="btn ghost" id="sysBtn" title="Save, menu, quit">☰</button></div></header>
    <nav class="sidebar" id="sidebar">${NAV.map((n) => (n.sec ? `<div class="sec">${esc(n.sec)}</div>` : `<a href="${n.href}"><span class="ico">${n.ico}</span>${esc(n.label)}${n.badge && c ? (() => { const v = n.badge(); return v ? `<span class="nav-badge ${n.amber ? 'amber' : ''}">${v}</span>` : ''; })() : ''}</a>`)).join('')}
      <div class="side-foot">Version ${esc(S.version)} · ${esc(ST.country)}</div></nav>
    <main class="main" id="main"></main></div>`;
  $('#menuBtn').onclick = () => $('#sidebar').classList.toggle('open');
  $('#themeSel').onchange = (e) => { PREF.set('theme', e.target.value); applyTheme(e.target.value); };
  if ($('#coSel')) $('#coSel').onchange = (e) => run('switch ' + e.target.value);
  $('#endBtn').onclick = () => (multi && S.ready ? run('unready') : run('end'));
  $('#jumpBtn').onclick = jumpDialog;
  $('#sysBtn').onclick = systemMenu;
  const ci = $('#cmdIn');
  ci.onkeydown = async (e) => {
    if (e.key === 'Enter' && ci.value.trim()) { const v = ci.value.trim(); ci.value = ''; HIST.push(v); HI = HIST.length; await run(v); }
    else if (e.key === 'ArrowUp') { if (HI > 0) { HI--; ci.value = HIST[HI]; } e.preventDefault(); }
    else if (e.key === 'ArrowDown') { if (HI < HIST.length) { HI++; ci.value = HIST[HI] || ''; } e.preventDefault(); }
  };
}
const HIST = []; let HI = 0;

async function jumpDialog() {
  const v = await form('Jump ahead', [{ name: 'how', label: 'How far', type: 'select', value: 'next', options: [['next', 'To the next moment that needs me'], ['+5', '5 working days'], ['+10', '10 working days'], ['date', 'To a date…']] },
    { name: 'date', label: 'Date (if chosen)', type: 'date', value: isoDay(S.day + 7) }], 'Jump', 'Time runs until something needs your attention (an answer, a problem, a deadline) or the chosen moment.');
  if (!v) return;
  run(v.how === 'next' ? 'jump' : v.how === 'date' ? 'jump ' + (euDate(v.date) || v.date) : 'jump ' + v.how);
}
function systemMenu() {
  const m = modal({ title: 'Game', body: `<div class="choices">
      <button class="choice" data-a="save"><b>💾 Save</b><span class="small muted">The game also saves automatically every day.</span></button>
      <button class="choice" data-a="menu"><b>⌂ Back to the main menu</b><span class="small muted">Saves${SESSION && SESSION.kind === 'multi' ? ' and leaves the multiplayer game' : ''} first.</span></button>
      <button class="choice" data-a="quit"><b>⏻ Save and quit</b><span class="small muted">Closes the game.</span></button></div>` });
  $$('[data-a]', m.el).forEach((b) => { b.onclick = async () => {
    m.close();
    try {
      if (b.dataset.a === 'save') { const r = await api.post('save'); toast(r.path ? 'Saved' : plain(r.out || 'Saved'), 'ok'); }
      if (b.dataset.a === 'menu') { if (SESSION && SESSION.kind === 'single') await api.post('save'); await api.post('leave'); clearInterval(POLL); S = null; location.hash = ''; renderHome(); }
      if (b.dataset.a === 'quit') { if (SESSION && SESSION.kind === 'single') await api.post('save'); homeAction('quit'); }
    } catch (e) { fail(e); }
  }; });
}

// ---------------------------------------------------------------- router
const ROUTES = [];
const route = (re, fn) => ROUTES.push([re, fn]);
function render() {
  if (!S) return;
  const keep = $('#main') ? $('#main').scrollTop : 0;
  const samePage = render._last === location.hash;
  renderShell();
  const h = location.hash.replace(/^#/, '') || '/';
  $$('#sidebar a').forEach((a) => { const href = a.getAttribute('href').slice(1); a.classList.toggle('active', href === '/' ? h === '/' : h === href || h.startsWith(href + '/')); });
  if (S.mode === 'multi' && S.waiting && S.waiting.length && S.ready) {
    const bar = document.createElement('div'); bar.className = 'waiting-bar';
    bar.innerHTML = `⏳ You are ready. Waiting for: <b>${esc(S.waiting.join(', '))}</b> <button class="btn sm" onclick="run('unready')">Not ready yet</button>`;
    $('#main').before(bar);
  }
  if (!co()) { pageFound(); return; }
  for (const [re, fn] of ROUTES) {
    const m = h.match(re);
    if (m) { try { fn(...m.slice(1).map(decodeURIComponent)); } catch (e) { console.error(e); $('#main').innerHTML = `<div class="panel"><h2>Something went wrong showing this page</h2><pre class="gt">${esc(e.stack || e)}</pre></div>`; } break; }
  }
  if (samePage) $('#main').scrollTop = keep;
  render._last = location.hash;
  bindRows();
}
// Phones: tables become stacked cards, each value labelled with its column
function labelTables(root) {
  $$('table.list', root).forEach((t) => {
    if (t.dataset.labelled === String(t.rows.length)) return;
    const heads = [...t.querySelectorAll('thead th')].map((th) => th.textContent.trim());
    t.querySelectorAll('tbody tr').forEach((tr) => [...tr.cells].forEach((td, i) => { if (heads[i] && !td.hasAttribute('data-label')) td.setAttribute('data-label', heads[i]); }));
    t.dataset.labelled = String(t.rows.length);
  });
}
new MutationObserver(() => labelTables(document)).observe(document.documentElement, { childList: true, subtree: true });
function bindRows() { $$('tr.click[data-href]').forEach((r) => { r.onclick = (e) => { if (e.target.closest('button,input,select,a')) return; location.hash = r.dataset.href; }; }); }
window.addEventListener('hashchange', () => { $$('.modal-bg').forEach((m) => m.remove()); render(); });

function page(title, actions = '', crumb = '') {
  $('#main').innerHTML = `${crumb ? `<div class="crumb">${crumb}</div>` : ''}<div class="page-head"><h1>${title}</h1><div class="actions">${actions}</div></div><div id="pc"></div>`;
  return $('#pc');
}
/* Buttons with data-run="command" (and optional data-confirm / data-show) run that command */
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-run]');
  if (!b) return;
  e.preventDefault();
  if (b.dataset.confirm && !(await confirmBox(b.dataset.confirm, b.dataset.ok || 'OK', b.dataset.cls || 'primary'))) return;
  b.disabled = true;
  await run(b.dataset.run.split(' ;; '), { show: b.dataset.show || 'toast', title: b.dataset.title });
  b.disabled = false;
});

function pageFound() {
  const pc = page('Found your company');
  pc.innerHTML = `<div class="panel" style="max-width:560px"><p>Welcome to the game, ${esc(S.player)}! Start your company to play.</p>
    <label class="f"><span>Company name</span><input id="fName"></label>
    <div class="grid2"><label class="f"><span>Field</span><select id="fField">${ST.root_fields.map((f) => `<option value="${f}">${esc(fieldName(f))}</option>`).join('')}</select></label>
    <label class="f"><span>Home city</span><select id="fCity">${Object.keys(ST.cities).sort().map((c) => `<option ${c === ST.default_city ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></label></div>
    <button class="btn primary" id="fGo">Found company</button></div>`;
  $('#fGo').onclick = () => run(`newcompany ${$('#fName').value || S.player + ' Installations'} | ${$('#fField').value} | ${$('#fCity').value}`);
}

window.addEventListener('DOMContentLoaded', () => { applyTheme(PREF.get('theme', 'system')); renderHome(); });
