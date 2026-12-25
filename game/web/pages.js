/* Control your Company - the pages. Lists, detail pages, the planning board and the
   calculation editor work like their FieldPlan counterparts. */
'use strict';
const ACTIVE_WO = ['planning', 'scheduled', 'in_progress'];
const q = (s) => (/\s|"/.test(s) ? `"${String(s).replace(/"/g, "'")}"` : s);   // quote an argument with spaces

// ================================================================ DASHBOARD
route(/^\/$/, () => {
  const c = co();
  const wos = vals(c.workorders);
  const cnt = (st) => wos.filter((w) => w.status === st).length;
  const reqOpen = vals(c.requests).filter((r) => r.status === 'open').length;
  const unread = c.inbox.filter((m) => !m.read).length;
  const pc = page(`Dashboard <span class="muted small" style="font-weight:400">${esc(c.name)} · HQ ${esc(c.hq)}</span>`,
    `<button class="btn" data-run="prospect">☎ Cold call</button><button class="btn" onclick="location.hash='#/console'">›_ Command line</button>`);
  const kpi = (v, l, href, cls = '', sub = '') => `<div class="kpi ${cls}" onclick="location.hash='${href}'"><div class="v">${v}</div><div class="l">${l}</div>${sub ? `<div class="s">${sub}</div>` : ''}</div>`;
  const today = workdays(S.day, 1)[0];
  const todayWos = wos.filter((w) => w.scheduled != null && w.status !== 'cancelled' && w.scheduled <= today && (w._end || w.scheduled) >= today && ACTIVE_WO.includes(w.status));
  const feed = NOTES.slice(-14).reverse().map((n) => `<div class="item"><div class="when">${n.day != null ? esc(fmtDay(n.day, true)) : ''}</div><pre class="gt">${gt(n.text)}</pre></div>`).join('');
  const news = S.world.news.slice(-6).reverse().map((n) => `<div class="item news"><div class="when">${esc(fmtDay(n.day, true))}</div>${gt(n.text)}</div>`).join('');
  pc.innerHTML = `<div class="grid4" style="margin-bottom:14px">
      ${kpi(money(c.cash), 'Cash', '#/finance', c.cash < 0 ? 'bad' : '', `Overdraft limit ${money(c.bank.overdraft)}`)}
      ${kpi(money(c.bank.debt), 'Loans', '#/bank', '', `Rating ${esc(c.bank.rating)} · base rate ${S.world.base_rate.toFixed(2)}%`)}
      ${kpi(Math.round(c.reputation), 'Reputation', '#/customers', c.reputation < 30 ? 'bad' : c.reputation > 70 ? 'good' : '', meter(c.reputation))}
      ${kpi(money(c._valuation), 'Company value', '#/players', '', `${Object.keys(c.employees).length} staff · ${Object.keys(c.vehicles).length} vehicles`)}
    </div>
    <div class="grid4" style="margin-bottom:14px">
      ${kpi(reqOpen, 'Open requests', '#/requests', reqOpen ? '' : '', 'waiting for a quote')}
      ${kpi(vals(c.quotes).filter((x) => ['pending', 'countered', 'late', 'requoted'].includes(x.status)).length, 'Quotes out', '#/quotes')}
      ${kpi(`${cnt('planning')} / ${cnt('scheduled')} / ${cnt('in_progress')}`, 'Plan / scheduled / busy', '#/wo')}
      ${kpi(unread, 'Unread mail', '#/mail', unread > 10 ? 'bad' : '')}
    </div>
    <div class="grid2">
      <div>
        <div class="panel"><div class="panel-head"><h2>Needs your attention</h2></div>
          ${c._alerts.length ? `<ul class="alerts">${c._alerts.map((a) => `<li>${gt(a)}</li>`).join('')}</ul>` : '<div class="alert-ok">✓ Nothing urgent. Find work: requests, cold calls, tenders.</div>'}</div>
        <div class="panel"><div class="panel-head"><h2>Today on site</h2><div class="actions"><a href="#/planning">Planning board →</a></div></div>
          ${todayWos.length ? table(['WO', 'Customer', 'Job', 'Crew', 'Progress'], todayWos.map((w) => tr([w.id, esc(cust(w.customer).name), esc(jobName(w.job)), esc(w.crew.map((e) => emp(e).name.split(' ')[0]).join(', ') || '-'), `<div class="progress"><i style="width:${(100 * w.hours_done / w.hours_total) || 0}%"></i></div>`], '#/wo/' + w.id))) : '<div class="empty">No work planned for today.</div>'}</div>
        <div class="panel"><div class="panel-head"><h2>Kaldoria news</h2><div class="actions"><a href="#/news">All news →</a></div></div><div class="feed">${news || '<div class="empty">No news yet.</div>'}</div></div>
      </div>
      <div class="panel"><div class="panel-head"><h2>Reports</h2><div class="actions"><span class="small muted">What happened each day</span></div></div><div class="feed" style="max-height:900px">${feed || '<div class="empty">Reports appear here after you end a day.</div>'}</div></div>
    </div>`;
});

// ================================================================ MAIL
route(/^\/mail(?:\/(.+))?$/, (id) => {
  const c = co();
  const box = PREF.get('mailbox', 'inbox');
  const list = box === 'inbox' ? c.inbox.slice().reverse() : c.outbox.slice().reverse();
  const sel = id ? list.find((m) => m.id === id) : null;
  const pc = page('Mail', `<button class="btn" data-run="read all">Mark all read</button>`);
  pc.innerHTML = `<div class="tabs"><a class="${box === 'inbox' ? 'active' : ''}" data-box="inbox">Inbox <span class="count">${c.inbox.filter((m) => !m.read).length}</span></a><a class="${box === 'outbox' ? 'active' : ''}" data-box="outbox">Sent</a></div>
    <div class="grid2 split ${sel ? 'has-sel' : ''}" style="grid-template-columns: 420px 1fr"><div class="panel flush" style="max-height:calc(100vh - 210px);overflow:auto">
      ${list.length ? list.map((m) => `<a class="conv ${sel && sel.id === m.id ? 'active' : ''}" href="#/mail/${m.id}" style="display:block;padding:9px 12px;border-bottom:1px solid var(--line-soft);color:var(--text)">
        <div class="flex"><b class="grow ell" style="${m.read === false ? '' : 'font-weight:400'}">${esc(m.from || m.to)}</b><span class="small muted">${esc(fmtDay(m.day))}</span></div>
        <div class="ell small ${m.read === false ? '' : 'muted'}">${m.read === false ? '● ' : ''}${gt(m.subject)}</div></a>`).join('') : '<div class="empty">No mail.</div>'}</div>
      <div class="panel">${sel ? `<a class="m-back" href="#/mail">‹ ${box === 'inbox' ? 'Inbox' : 'Sent'}</a><h2>${gt(sel.subject)}</h2><div class="small muted" style="margin-bottom:10px">${box === 'inbox' ? 'From' : 'To'} ${esc(sel.from || sel.to)} · ${esc(fmtDay(sel.day, true))}${sel.ref ? ' · about ' + esc(sel.ref) : ''}</div><pre class="gt" style="font-family:inherit;font-size:14px">${gt(sel.body)}</pre>${mailActions(sel)}` : '<div class="empty">Select a message.</div>'}</div></div>`;
  $$('[data-box]', pc).forEach((a) => { a.onclick = () => { PREF.set('mailbox', a.dataset.box); location.hash = '#/mail'; render(); }; });
  if (sel && box === 'inbox' && sel.read === false) run('read ' + sel.id, { show: 'none' });
});
function mailActions(m) {
  const ref = m.ref || '';
  const out = [];
  if (/^Q\d/.test(ref)) out.push(`<a class="btn" href="#/quotes">Open quotes</a>`);
  if (/^WO\d/.test(ref)) out.push(`<a class="btn" href="#/wo/${ref}">Open ${ref}</a>`);
  if (/^R\d/.test(ref)) out.push(`<a class="btn" href="#/requests">Open requests</a>`);
  const m2 = (m.body || '').match(/\b(CA\d+|RFQ\d+|MC\d+|SC\d+|LN\d+|OF\d+)\b/);
  if (m2 && m2[1].startsWith('CA')) out.push(`<a class="btn" href="#/calcs/${m2[1]}">Open ${m2[1]}</a>`);
  if (m2 && m2[1].startsWith('RFQ')) out.push(`<a class="btn" href="#/wo">Open work orders</a>`);
  return out.length ? `<div class="flex" style="margin-top:14px">${out.join('')}</div>` : '';
}

// ================================================================ REQUESTS
route(/^\/requests$/, () => {
  const c = co();
  const all = PREF.get('req-all', false);
  const list = sortBy(vals(c.requests).filter((r) => all || r.status === 'open'), (r) => r.expires);
  const pc = page('Requests', `<button class="btn" id="addReq">＋ Register request</button><button class="btn" data-run="prospect">☎ Cold call</button><button class="btn" id="advBtn">📣 Advertise</button>`);
  pc.innerHTML = `<div class="tabs"><a class="${all ? '' : 'active'}" data-all="0">Open <span class="count">${vals(c.requests).filter((r) => r.status === 'open').length}</span></a><a class="${all ? 'active' : ''}" data-all="1">All</a></div>
    <div class="panel flush">${table(['Request', 'Customer', 'City', 'Job', 'Wished system', 'Wants start', 'Quote before', 'Market price', 'Status', ''], list.map((r) => {
      const cu = cust(r.customer); const m = prod(r.model);
      const late = r.status === 'open' && r.expires <= S.day + 1;
      return tr([`<b>${r.id}</b>`, esc(cu.name), esc(cu.city), esc(jobName(r.job)) + (sizeText(r.job, r.qty) ? ` <span class="small muted">· ${esc(sizeText(r.job, r.qty))}</span>` : '') + ((r.extras || []).length ? ` <span class="badge rfq" title="${esc('Combined order: ' + reqItems(r).map((x) => jobName(x.job)).join(' + '))}">+${r.extras.length} more</span>` : '') + wishBadge(r) + (r._banned ? ' <span class="badge cancelled">banned</span>' : ''), m ? esc(m.name) : '<span class="muted">-</span>',
        esc(fmtDay(r.desired)), late ? `<b class="t-red">${esc(fmtDay(r.expires))}</b>` : esc(fmtDay(r.expires)), { r: r._fair ? money(r._fair) : '-' }, badge(r.status),
        (r.lead ? badge('competitive') : '') + (r.rfq ? badge('rfq', 'RFQ') : '') + (r.status === 'open' ? ` <button class="btn sm primary" data-req="${r.id}">Handle</button>` : '')]);
    }), { empty: 'No open requests. Try a cold call, advertising or calling your customers.' })}</div>`;
  $$('[data-all]', pc).forEach((a) => { a.onclick = () => { PREF.set('req-all', a.dataset.all === '1'); render(); }; });
  $$('[data-req]', pc).forEach((b) => { b.onclick = () => requestDialog(b.dataset.req); });
  $$('tbody tr', pc).forEach((row, i) => { row.classList.add('click'); row.onclick = (e) => { if (!e.target.closest('button')) requestDialog(list[i].id); }; });
  $('#addReq').onclick = addRequestDialog;
  $('#advBtn').onclick = async () => { const v = await form('Advertising campaign', [{ name: 'amt', label: 'Budget (€150 per day)', type: 'number', value: 1500, min: 300 }], 'Start campaign'); if (v) run('advertise ' + v.amt); };
});

async function requestDialog(rid) {
  const c = co(); const r = c.requests[rid]; if (!r) return;
  const cu = cust(r.customer);
  const est = await api.post('cmd', { lines: ['estimate ' + rid], state: false });
  const fair = r._fair || 1000;
  const existing = vals(c.calcs).find((x) => x.request === rid && x.status === 'draft');
  const m = modal({ title: `Request ${rid} - ${jobName(r.job)}${(r.extras || []).length ? ` + ${r.extras.length} more` : ''}`, wide: true, body: `
    <div class="grid2"><div>
      <div class="kv"><div>Customer</div><div><a href="#/customers/${cu.id}">${esc(cu.name)}</a> (${esc(cu.type)})</div><div>Address</div><div>${esc(cu.street)}, ${esc(cu.city)}</div>
      <div>Contact</div><div>${esc(cu.contact)} · ${esc(cu.phone)}</div><div>Wants start</div><div>${esc(fmtDay(r.desired, true))}${r._accept_until != null ? `<br><span class="small muted">accepts a start until ${esc(fmtDay(r._accept_until))}</span>` : ''}</div><div>Quote before</div><div><b>${esc(fmtDay(r.expires, true))}</b></div></div>
      ${(r.extras || []).length ? `<div class="section-title">Combined order: one quote for everything</div><ol class="items">${reqItems(r).map((x) => `<li><b>${esc(jobName(x.job))}</b>${sizeText(x.job, x.qty) ? ' · ' + esc(sizeText(x.job, x.qty)) : ''}${prod(x.model) ? ' · ' + esc(prod(x.model).name) : ''}</li>`).join('')}</ol><p class="small muted">Your price covers all of it. When they accept, each job becomes its own work order.</p>`
        : sizeText(r.job, r.qty) ? `<p class="small">Size: <b>${esc(sizeText(r.job, r.qty))}</b></p>` : ''}
      ${r.note ? `<p class="small">${wishBadge(r)} “${esc(r.note)}”</p>` : ''}
      ${r.lead ? `<p class="small">${badge('competitive')} The customer also asked other companies. The lowest good offer wins.</p>` : ''}
      ${r.rfq ? `<p class="small">${badge('rfq', 'RFQ')} Another company asks you to quote as their subcontractor.</p>` : ''}
      <div class="section-title">Quick quote</div>
      <div class="form-grid"><label class="f"><span>Price excl. VAT (market ≈ ${money(fair)})</span><input id="qPrice" type="number" value="${Math.round(fair / 10) * 10}"></label>
      <label class="f"><span>Start date</span><input id="qStart" type="date" value="${isoDay(Math.max(r.desired, workdays(S.day + 1, 6)[5]))}"><span class="small" id="qStartNote"></span></label>
      <label class="f"><span>Price valid until</span><input id="qValid" type="date" value="${isoDay(workdays(S.day + 1, 15)[14])}"></label></div>
    </div><div><div class="section-title" style="margin-top:0">Estimate</div><pre class="gt" style="max-height:380px;overflow:auto">${gt(est.out)}</pre></div></div>`,
    buttons: [{ label: 'Refuse request', cls: 'danger', onClick: async (close) => { const v = await form('Refuse ' + rid, [{ name: 'why', label: 'Reason (sent to the customer)', value: 'we cannot take on this job at the moment', wide: true }], 'Refuse'); if (v) { close(); run(`refuse ${rid} ${v.why}`); } } },
      { label: existing ? `Open calculation ${existing.id}` : 'Make a calculation', onClick: async (close) => { close(); if (existing) { location.hash = '#/calcs/' + existing.id; return; } const res = await run('calc new ' + rid, { show: 'none' }); const mm = res && res.out.match(/Calculation (CA\d+)/); if (mm) location.hash = '#/calcs/' + mm[1]; else if (res) toast(plain(res.out), 'error'); } },
      { label: 'Send quote', cls: 'primary', onClick: (close, bg) => { close(); run(`quote ${rid} ${$('#qPrice', bg).value} start=${euDate($('#qStart', bg).value)} valid=${euDate($('#qValid', bg).value)}`); } }] });
  const qs = $('#qStart', m.el); const note = $('#qStartNote', m.el);
  if (qs && note && r._accept_until != null) {
    const upd = () => { const late = qs.value && qs.value > isoDay(r._accept_until);
      note.className = 'small ' + (late ? 't-red' : 'muted');
      note.textContent = late ? `More than a month after ${fmtDay(r.desired)}: the customer will complain and is less likely to accept.` : `The customer accepts a start until ${fmtDay(r._accept_until)}.`; };
    qs.oninput = upd; qs.onchange = upd; upd();
  }
  return m;
}
// size of a job ("12 fittings") and the items of a combined order
function sizeText(job, qty) {
  const j = ST.jobs[job] || {}; const unit = j.unit || 'unit';
  return (j.qty_range || qty > 1) ? `${qty} ${unit}${qty !== 1 && !unit.endsWith('s') ? 's' : ''}` : '';
}
function reqItems(r) { return [{ job: r.job, model: r.model, qty: r.qty }].concat(r.extras || []); }
const WISH = { urgent: ['urgent', 'warning'], price: ['price-driven', 'cancelled'], premium: ['wants top quality', 'ok'], flexible: ['flexible date', 'paid'], evening: ['call first', 'draft'] };
function wishBadge(r) { const w = WISH[r.wish]; return w ? ` <span class="badge ${w[1]}" title="${esc(r.note || '')}">${w[0]}</span>` : ''; }
// choose a supplier: shows each supplier's stock and delivery time for the product
async function supplierForm(title, mid, qty, fields, button) {
  const sup = Object.entries(ST.suppliers).filter(([, s]) => s.sells === 'products').map(([k, s]) => [k, s.name]);
  if (!mid) return form(title, (fields || []).concat([{ name: 'sup', label: 'Supplier', type: 'select', options: [['', 'Automatic: standard wholesaler, or the fastest'], ...sup] }]), button || 'Order', 'Only installation materials: delivered in about 2 working days.');
  let d = null;
  try { const r = await api.post('cmd', { lines: [`supply ${mid} ${qty} json`], state: false }); d = JSON.parse(plain(r.out).trim()); } catch (e) { d = null; }
  if (!d) return form(title, (fields || []).concat([{ name: 'sup', label: 'Supplier', type: 'select', options: [['', 'Automatic'], ...sup] }]), button || 'Order');
  const opts = d.options.slice().sort((a, b) => (a.days == null) - (b.days == null) || (a.days || 0) - (b.days || 0));
  const best = d.options.find((o) => o.supplier === d.best);
  const rows = opts.map((o) => `<tr class="${o.days == null ? 'muted' : ''}"><td><label class="sup-opt"><input type="radio" name="supPick" value="${o.supplier}" ${o.days == null ? 'disabled' : ''}> ${esc(o.name)}</label></td>
    <td class="r">${o.stock == null ? '-' : o.stock}</td><td class="r">${o.days == null ? '-' : money(o.total)}</td><td>${o.days == null ? 'cannot deliver' : `<b>${o.days}</b> working day${o.days === 1 ? '' : 's'}`}</td><td class="small muted">${esc(o.how)}</td></tr>`).join('');
  const body = `<p class="small muted">${esc(d.name)} ×${d.qty}. Every supplier has its own stock: from the shelf it comes in a day or a few, otherwise it is ordered from the factory.</p>
    <table class="tbl sup-tbl"><thead><tr><th>Supplier</th><th class="r">In stock</th><th class="r">Price excl. VAT</th><th>Delivery</th><th></th></tr></thead><tbody>
    <tr><td colspan="5"><label class="sup-opt"><input type="radio" name="supPick" value="" checked> <b>Automatic</b>: ${best ? `${esc(best.name)}, ${best.days} working day${best.days === 1 ? '' : 's'}` : 'nobody can deliver now'}</label></td></tr>${rows}</tbody></table>`;
  return new Promise((resolve) => {
    let done = false;
    const fhtml = (fields || []).map((f) => `<label class="f"><span>${esc(f.label)}</span><input name="${f.name}" type="${f.type || 'text'}" value="${esc(String(f.value ?? ''))}" ${f.min != null ? `min="${f.min}"` : ''}></label>`).join('');
    const m = modal({ title, wide: true, body: (fhtml ? `<div class="form-grid">${fhtml}</div>` : '') + body,
      buttons: [{ label: 'Cancel', onClick: (close) => { done = true; close(); resolve(null); } },
        { label: button || 'Order', cls: 'primary', onClick: (close, bg) => { const v = { sup: ($('input[name=supPick]:checked', bg) || {}).value || '' }; (fields || []).forEach((f) => { v[f.name] = $(`[name=${f.name}]`, bg).value; }); done = true; close(); resolve(v); } }] });
    const obs = new MutationObserver(() => { if (!document.body.contains(m.el)) { obs.disconnect(); if (!done) resolve(null); } });
    obs.observe($('#modal-root'), { childList: true });
  });
}
const supArg = (v) => (v && v.sup ? ` supplier=${v.sup}` : '');
async function addRequestDialog() {
  const c = co();
  const jobs = Object.entries(ST.jobs).filter(([, j]) => !j.maint && c.fields.includes(j.field));
  const v = await form('Register a request', [{ name: 'cu', label: 'Customer', type: 'select', options: vals(c.customers).map((x) => [x.id, `${x.name} (${x.city})`]) },
    { name: 'job', label: 'Job', type: 'select', options: jobs.map(([k, j]) => [k, j.name]) }], 'Register', 'For example after a customer called you.');
  if (v) run(`request add ${v.cu} ${v.job}`);
}

// ================================================================ CALCULATIONS
route(/^\/calcs$/, () => {
  const c = co();
  const all = PREF.get('calc-all', false);
  const list = sortBy(vals(c.calcs).filter((x) => all || ['draft', 'pending', 'countered', 'late', 'requoted', 'missed'].includes(x._status)), (x) => -idNum(x.id));
  const pc = page('Calculations', `<button class="btn primary" id="newCalc">＋ New calculation</button>`);
  pc.innerHTML = `<p class="muted small" style="margin-top:-6px">A calculation is the costing behind a quote. <b>Send by</b> is when the customer wants your quote; <b>valid until</b> is how long your price holds.</p>
    <div class="tabs"><a class="${all ? '' : 'active'}" data-all="0">Open</a><a class="${all ? 'active' : ''}" data-all="1">All</a></div>
    <div class="panel flush">${table(['Calc', 'Request', 'Customer', 'Job', 'Cost', 'Price', 'Margin', 'Send by', 'Valid until', 'Status'], list.map((x) => {
      const r = c.requests[x.request] || {}; const cu = cust(r.customer);
      const due = x._status === 'draft' && x.due <= S.day + 2 ? `<b class="t-red">${esc(fmtDay(x.due))}</b>` : esc(fmtDay(x.due));
      return tr([`<b>${x.id}</b>`, esc(x.request), esc(cu.name), esc(jobName(r.job)), { r: money(x._cost) }, { r: `<b>${money(x._price)}</b>` },
        { r: `<span class="${x._margin < 5 ? 't-red' : x._margin < 15 ? 't-yellow' : 't-green'}">${x._margin.toFixed(0)}%</span>` }, due, esc(fmtDay(x.valid_until)), badge(x._status)], '#/calcs/' + x.id);
    }), { empty: 'No calculations. Open a request and choose "Make a calculation".' })}</div>`;
  $$('[data-all]', pc).forEach((a) => { a.onclick = () => { PREF.set('calc-all', a.dataset.all === '1'); render(); }; });
  $('#newCalc').onclick = async () => {
    const open = vals(c.requests).filter((r) => r.status === 'open');
    if (!open.length) return toast('There are no open requests.', 'error');
    const v = await form('New calculation', [{ name: 'r', label: 'Request', type: 'select', options: open.map((r) => [r.id, `${r.id} - ${jobName(r.job)} for ${cust(r.customer).name}`]) }], 'Create');
    if (!v) return;
    const res = await run('calc new ' + v.r, { show: 'none' });
    const mm = res && res.out.match(/Calculation (CA\d+)/); if (mm) location.hash = '#/calcs/' + mm[1]; else if (res) toast(plain(res.out), 'error');
  };
});

route(/^\/calcs\/(CA\d+)$/, (id) => {
  const c = co(); const x = c.calcs[id];
  if (!x) { page('Calculation not found'); return; }
  const r = c.requests[x.request] || {}; const cu = cust(r.customer); const job = ST.jobs[r.job] || {};
  const draft = x.status === 'draft';
  const qq = x.quote ? c.quotes[x.quote] : null;
  const pc = page(`Calculation ${id} ${badge(x._status)}`, draft ? `<button class="btn danger" data-run="calc delete ${id}" data-confirm="Delete this calculation?">Delete</button><button class="btn" data-run="calc rebuild ${id}" title="Recreate the standard lines">↻ Rebuild lines</button><button class="btn primary" data-run="calc send ${id}">✉ Send quote</button>` : '',
    `<a href="#/calcs">Calculations</a> › ${id}`);
  const cell = (i, key, v, editable) => (editable ? `<input class="num" type="number" step="${key === 'qty' ? '0.25' : '0.01'}" value="${v}" data-line="${i + 1}" data-key="${key}">` : (key === 'qty' ? v : money2(v)));
  const fairPrice = r._fair;
  pc.innerHTML = `${qq && qq.status === 'late' ? `<div class="hold-banner"><b>${esc(cu.name)} answered after your price expired and still wants ${money(qq.price)}.</b> Answer before ${esc(fmtDay(qq.late_deadline, true))}, or they give up.
      <div class="flex" style="margin-top:8px"><button class="btn ok" data-run="calc honour ${id}">Honour the price</button><button class="btn" id="requote">Send a new price…</button><button class="btn danger" data-run="calc decline ${id}">Decline</button></div></div>` : ''}
    <div class="grid2" style="grid-template-columns: 2fr 1fr">
      <div>
        <div class="panel"><div class="panel-head"><h2>${esc(job.name || r.job)} for ${esc(cu.name)}</h2><div class="actions">${r.lead ? badge('competitive') : ''}${r.rfq ? badge('rfq', 'RFQ') : ''}</div></div>
          <div class="kv wide"><div>Request</div><div>${esc(x.request)} · ${badge(r.status || '-')}</div><div>Site</div><div>${esc(cu.street)}, ${esc(cu.city)} ${cu.building ? `<span class="chip">${esc(cu.building)}${cu.floor ? ', floor ' + cu.floor : ''}</span>` : ''}${cu.centre ? '<span class="chip">city centre</span>' : ''}</div>
          ${x.quote ? `<div>Quote</div><div>${esc(x.quote)} · ${badge(qq ? qq.status : '-')}</div>` : ''}${x.wo ? `<div>Work order</div><div><a href="#/wo/${x.wo}">${x.wo}</a></div>` : ''}</div></div>
        <div class="panel"><div class="panel-head"><h2>Lines</h2></div>
          <table class="lines-edit"><thead><tr><th>#</th><th>Kind</th><th>Description</th><th class="num">Qty</th><th>Unit</th><th class="num">Cost / unit</th><th class="num">Price / unit</th><th class="num">Price</th><th></th></tr></thead><tbody>
          ${x.lines.map((l, i) => `<tr><td>${i + 1}</td><td><span class="chip">${esc(l.kind)}</span></td><td>${esc(l.desc)}</td>
            <td class="num">${cell(i, 'qty', l.qty, draft)}</td><td>${esc(l.unit)}</td>
            <td class="num">${cell(i, 'cost', l.cost, draft && !['labour', 'product'].includes(l.kind))}</td><td class="num">${cell(i, 'price', l.price, draft)}</td>
            <td class="num"><b>${money2(l.qty * l.price)}</b></td><td>${draft && !['labour', 'product'].includes(l.kind) ? `<button class="btn sm icon danger" data-run="calc line ${id} del ${i + 1}" title="Remove line">✕</button>` : ''}</td></tr>`).join('')}
          </tbody></table>
          ${draft ? `<div class="flex wrap" style="margin-top:10px"><input id="nlDesc" placeholder="Extra line, e.g. Crane hire" style="max-width:260px"><input id="nlQty" type="number" value="1" step="0.25" style="width:80px"><input id="nlCost" type="number" placeholder="cost / unit" style="width:120px"><input id="nlPrice" type="number" placeholder="price (optional)" style="width:130px"><button class="btn" id="nlAdd">＋ Add line</button></div>` : ''}
        </div>
      </div>
      <div>
        <div class="panel"><div class="panel-head"><h2>Totals</h2></div>
          <div class="totals" style="width:auto"><div><span>Total cost</span><span>${money2(x._cost)}</span></div><div><span>Market price</span><span class="muted">${fairPrice ? money(fairPrice) : '-'}</span></div>
          <div class="g"><span>Quote price</span><span>${money(x._price)}</span></div><div><span>Margin</span><b class="${x._margin < 5 ? 't-red' : x._margin < 15 ? 't-yellow' : 't-green'}">${x._margin.toFixed(1)}%</b></div></div></div>
        <div class="panel"><div class="panel-head"><h2>Pricing & dates</h2></div>
          <label class="f"><span>Labour rate per hour</span><input type="number" data-set="rate" value="${x.labour_rate}" ${draft ? '' : 'disabled'}></label>
          <label class="f"><span>Markup on products & materials (%)</span><input type="number" data-set="markup" value="${x.markup}" ${draft ? '' : 'disabled'}></label>
          <label class="f"><span>Discount (%)</span><input type="number" data-set="discount" value="${x.discount}" ${draft ? '' : 'disabled'}></label>
          <label class="f"><span>Fixed price (empty = calculated)</span><input type="number" data-set="price" value="${x.fixed_price || ''}" placeholder="auto" ${draft ? '' : 'disabled'}></label>
          ${job.system ? `<label class="f"><span>System</span><select data-set="model" ${draft ? '' : 'disabled'}>${vals(S.world.products).filter((m) => m.category === job.system && m.status !== 'discontinued').map((m) => `<option value="${m.id}" ${m.id === x.model ? 'selected' : ''}>${esc(m.name)} - ${money(m._price)} (${m.lead} days${m.status === 'eol' ? ', end of life' : ''})</option>`).join('')}</select></label>` : ''}
          <label class="f"><span>Send by (the customer's deadline)</span><input type="date" value="${isoDay(x.due)}" disabled></label>
          <label class="f"><span>Start date</span><input type="date" data-set="start" value="${isoDay(x.start)}" ${draft ? '' : 'disabled'}></label>
          <label class="f"><span>Price valid until</span><input type="date" data-set="valid" value="${isoDay(x.valid_until)}" ${draft ? '' : 'disabled'}></label></div>
        ${draft ? `<div class="panel"><div class="panel-head"><h2>Checklist</h2></div><ul class="checklist">${(x._probs || []).map((p) => `<li class="no">${esc(p)}</li>`).join('') || '<li>Ready to send</li>'}</ul></div>` : ''}
      </div></div>`;
  $$('[data-line]', pc).forEach((inp) => { inp.onchange = () => run(`calc line ${id} set ${inp.dataset.line} ${inp.dataset.key} ${inp.value || 0}`, { show: 'errors' }); });
  $$('[data-set]', pc).forEach((inp) => { inp.onchange = () => run(`calc ${inp.dataset.set} ${id} ${inp.value === '' ? 'off' : inp.type === 'date' ? euDate(inp.value) : inp.value}`, { show: 'errors' }); });
  if ($('#nlAdd')) $('#nlAdd').onclick = () => { const d = $('#nlDesc').value.trim(); const cost = $('#nlCost').value; if (!d || !cost) return toast('Fill in a description and a cost', 'error'); run(`calc line ${id} add ${q(d)} ${$('#nlQty').value || 1} ${cost} ${$('#nlPrice').value}`.trim(), { show: 'errors' }); };
  if ($('#requote')) $('#requote').onclick = async () => { const v = await form('New price', [{ name: 'p', label: 'New price excl. VAT', type: 'number', value: Math.round(qq.price * 1.08) }], 'Send'); if (v) run(`calc requote ${id} ${v.p}`); };
});

// ================================================================ QUOTES
route(/^\/quotes$/, () => {
  const c = co();
  const all = PREF.get('q-all', false);
  const list = sortBy(vals(c.quotes).filter((x) => all || ['pending', 'countered', 'late', 'requoted'].includes(x.status)), (x) => -idNum(x.id));
  const pc = page('Quotes');
  pc.innerHTML = `<div class="tabs"><a class="${all ? '' : 'active'}" data-all="0">Waiting</a><a class="${all ? 'active' : ''}" data-all="1">All</a></div>
    <div class="panel flush">${table(['Quote', 'Request', 'Customer', 'Job', 'Price', 'Start', 'Valid until', 'Status', ''], list.map((x) => {
      const r = c.requests[x.request] || {}; const cu = cust(r.customer);
      let act = '';
      if (x.status === 'countered') act = `<button class="btn sm ok" data-run="quote accept ${x.id}">Accept ${money(x.counter)}</button> <button class="btn sm" data-counter="${x.id}">Counter</button> <button class="btn sm danger" data-run="quote withdraw ${x.id}">Withdraw</button>`;
      if (x.status === 'late') act = `<button class="btn sm ok" data-run="quote honour ${x.id}">Honour</button> <button class="btn sm" data-requote="${x.id}">New price</button> <button class="btn sm danger" data-run="calc decline ${x.id}">Decline</button>`;
      if (x.status === 'pending') act = `<button class="btn sm danger" data-run="quote withdraw ${x.id}" data-confirm="Withdraw quote ${x.id}?">Withdraw</button>`;
      return tr([`<b>${x.id}</b>`, esc(x.request), esc(cu.name), esc(jobName(r.job)), { r: money(x.price) }, esc(fmtDay(x.start)), x.valid_until != null ? esc(fmtDay(x.valid_until)) : '-',
        badge(x.status, x.status === 'countered' ? 'counter offer ' + money(x.counter) : x.status === 'late' ? 'late answer - reply by ' + fmtDay(x.late_deadline) : null) + (r.lead ? ' ' + badge('competitive') : ''), act], x.calc ? '#/calcs/' + x.calc : null);
    }), { empty: 'No quotes waiting for an answer.' })}</div>`;
  $$('[data-all]', pc).forEach((a) => { a.onclick = () => { PREF.set('q-all', a.dataset.all === '1'); render(); }; });
  $$('[data-counter]', pc).forEach((b) => { b.onclick = async () => { const v = await form('Counter offer', [{ name: 'p', label: 'Your price', type: 'number', value: Math.round((c.quotes[b.dataset.counter].price + c.quotes[b.dataset.counter].counter) / 2) }], 'Send'); if (v) run(`quote counter ${b.dataset.counter} ${v.p}`); }; });
  $$('[data-requote]', pc).forEach((b) => { b.onclick = async () => { const v = await form('New price', [{ name: 'p', label: 'New price', type: 'number', value: Math.round(c.quotes[b.dataset.requote].price * 1.08) }], 'Send'); if (v) run(`calc requote ${b.dataset.requote} ${v.p}`); }; });
});

// ================================================================ CUSTOMERS
// phone a customer about an overdue invoice (once a day per invoice)
function callBtn(i) {
  if (i.status !== 'sent' || S.day <= i.due) return '';
  const today = (i.call_days || []).slice(-1)[0] === S.day;
  return `<button class="btn sm" data-run="call ${i.id}" data-show="modal" data-title="Call about ${i.id}" ${today ? 'disabled title="You already called about this invoice today"' : 'title="Phone the customer and ask them to pay (counts as a reminder)"'}>☎ Call</button> `;
}
// search on customer number (CU12 or 12) or on name, city, street, contact, e-mail, phone
function customerMatch(x, qs) {
  const t = (qs || '').trim().toLowerCase();
  if (!t) return true;
  const n = /^(cu)?\s*(\d+)$/.exec(t);
  if (n) return x.id.toLowerCase() === 'cu' + n[2];
  return [x.id, x.name, x.city, x.street, x.contact, x.email, x.phone].join(' ').toLowerCase().includes(t);
}
route(/^\/customers$/, () => {
  const c = co();
  const qs = PREF.get('cu-q', '');
  const list = sortBy(vals(c.customers), (x) => x.name).filter((x) => customerMatch(x, qs));
  const pc = page('Customers', `<button class="btn primary" id="addCu">＋ New customer</button>`);
  pc.innerHTML = `<div class="toolbar"><input id="cuQ" placeholder="Search customer number (CU12 or 12), name, city, street…" title="Type a customer number like CU12 or just 12 to find that customer" value="${esc(qs)}" style="max-width:320px"></div>
    <div class="panel flush">${table(['ID', 'Name', 'Type', 'Address', 'City', 'Building', 'Contact', 'Phone', 'Jobs', 'Satisfaction'], list.map((x) => tr([x.id, `<b>${esc(x.name)}</b>${x.company ? ' ' + badge('rfq', 'company') : ''}`, esc(x.type), esc(x.street), esc(x.city), esc(x.building || '-') + (x.floor ? ` · fl. ${x.floor}` : ''), esc(x.contact), esc(x.phone), x.jobs_done, x.satisfaction != null ? Math.round(x.satisfaction) : '-'], '#/customers/' + x.id)), { empty: qs ? `No customer matches “${esc(qs)}”.` : 'No customers yet.' })}</div>`;
  $('#cuQ').oninput = (e) => { PREF.set('cu-q', e.target.value); clearTimeout(window._cq); window._cq = setTimeout(() => { render(); const i = $('#cuQ'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }, 250); };
  $('#addCu').onclick = async () => {
    const v = await form('New customer', [{ name: 'name', label: 'Name', wide: true }, { name: 'type', label: 'Type', type: 'select', options: [['consumer', 'Consumer'], ['business', 'Business']] },
      { name: 'city', label: 'City', type: 'select', value: c.hq, options: Object.keys(ST.cities).sort().map((x) => [x, x]) }, { name: 'street', label: 'Street & number (empty = pick one)' },
      { name: 'building', label: 'Building', type: 'select', options: [['', '(automatic)'], ['house', 'House'], ['apartment', 'Apartment'], ['office', 'Office'], ['industrial', 'Industrial unit']] }, { name: 'floor', label: 'Floor', type: 'number', value: 0 },
      { name: 'contact', label: 'Contact person' }, { name: 'email', label: 'E-mail' }, { name: 'phone', label: 'Phone' }], 'Create');
    if (!v || !v.name) return;
    const parts = [`customer add name=${q(v.name)} type=${v.type} city=${q(v.city)}`];
    for (const k of ['street', 'building', 'contact', 'email', 'phone']) if (v[k]) parts.push(`${k}=${q(v[k])}`);
    if (+v.floor) parts.push('floor=' + (+v.floor));
    run(parts.join(' '));
  };
});
route(/^\/customers\/(CU\d+)$/, (id) => {
  const c = co(); const x = c.customers[id];
  if (!x) { page('Customer not found'); return; }
  const pc = page(esc(x.name), `<button class="btn" data-run="call ${id}" data-show="modal">☎ Call</button><button class="btn" data-run="email ${id} promo">✉ Send offer</button><button class="btn" id="mcOffer">✍ Maintenance contract</button><button class="btn" id="cuReq">＋ Request</button>`, `<a href="#/customers">Customers</a> › ${id}`);
  const reqs = vals(c.requests).filter((r) => r.customer === id);
  const wos = vals(c.workorders).filter((w) => w.customer === id);
  const inv = vals(c.invoices).filter((i) => i.customer === id);
  pc.innerHTML = `<div class="grid2"><div class="panel"><div class="kv wide">
      <div>Type</div><div>${esc(x.type)}${x.company ? ' · company of another player' : ''}</div><div>Contact</div><div>${esc(x.contact)}</div><div>E-mail</div><div>${esc(x.email)}</div><div>Phone</div><div>${esc(x.phone)}</div>
      <div>Address</div><div>${esc(x.street)}<br>${esc(x.city)} · ${c._distances[x.city]} km from HQ</div><div>Building</div><div>${esc(x.building || '-')}${x.floor ? ', floor ' + x.floor : ''}</div>
      <div>District</div><div>${esc(x.district || '-')}${x.centre ? ' (city centre: parking takes time)' : ''}</div><div>Jobs done</div><div>${x.jobs_done}</div><div>Satisfaction</div><div>${x.satisfaction != null ? meter(x.satisfaction) : '-'}</div><div>Notes</div><div>${esc(x.notes || '-')}</div></div>
      <div class="flex" style="margin-top:12px"><button class="btn sm" id="cuNotes">Edit notes</button><a class="btn sm" href="#/map/${encodeURIComponent(x.city)}">Show on map</a></div></div>
    <div class="map-box">${miniCityMap(x)}</div></div>
    <div class="panel"><h2>Requests</h2>${table(['Request', 'Job', 'Created', 'Status'], reqs.map((r) => tr([r.id, esc(jobName(r.job)), esc(fmtDay(r.created)), badge(r.status)])), { empty: 'No requests.' })}</div>
    <div class="panel"><h2>Work orders</h2>${table(['WO', 'Job', 'Price', 'Status'], wos.map((w) => tr([w.id, esc(jobName(w.job)), { r: money(w.price) }, badge(w.status)], '#/wo/' + w.id)), { empty: 'No work orders.' })}</div>
    <div class="panel"><h2>Invoices</h2>${table(['Invoice', 'Amount', 'Due', 'Status', ''], inv.map((i) => tr([i.id, { r: money(i.amount) }, S.day > i.due && i.status === 'sent' ? `<b class="t-red">${esc(fmtDay(i.due))}</b>` : esc(fmtDay(i.due)), badge(i.status === 'sent' && S.day > i.due ? 'overdue' : i.status), callBtn(i)])), { empty: 'No invoices.' })}</div>`;
  $('#cuNotes').onclick = async () => { const v = await form('Notes', [{ name: 'n', label: 'Notes', value: x.notes || '', wide: true }], 'Save'); if (v) run(`customer edit ${id} notes=${q(v.n || '-')}`); };
  $('#cuReq').onclick = async () => { const jobs = Object.entries(ST.jobs).filter(([, j]) => !j.maint && c.fields.includes(j.field)); const v = await form('Register a request', [{ name: 'job', label: 'Job', type: 'select', options: jobs.map(([k, j]) => [k, j.name]) }], 'Register'); if (v) run(`request add ${id} ${v.job}`); };
  $('#mcOffer').onclick = () => maintenanceDialog(id);
  const pin = $('.pin', pc); if (pin) pin.style.cursor = 'default';
});
async function maintenanceDialog(cuId) {
  const c = co();
  const v = await form('Offer a maintenance contract', [{ name: 'cu', label: 'Customer', type: 'select', value: cuId, options: vals(c.customers).map((x) => [x.id, x.name]) },
    { name: 'field', label: 'Field', type: 'select', options: c.fields.map((f) => [f, fieldName(f)]) }, { name: 'fee', label: 'Fee per month (excl. VAT)', type: 'number', value: 45 },
    { name: 'visits', label: 'Visits per year', type: 'number', value: 1, min: 1 }], 'Send offer', 'A monthly fee for regular maintenance visits. Either side can end it with one month notice.');
  if (v) run(`contract offer ${v.cu} ${v.field} ${v.fee} visits=${v.visits}`);
}

// ================================================================ WORK ORDERS
// a tag for planned work that did not happen
const missedTag = (w) => {
  const open = w._missed || []; const all = w.missed || [];
  if (open.length) return `<span class="badge missed" title="${esc(open.map((m) => `${fmtDay(m.day)} ${String(8 + m.hour).padStart(2, '0')}:00 - ${m.why}`).join('\n'))}">missed ×${open.length}</span>`;
  if (all.length) return `<span class="badge missed-old" title="${esc(all.map((m) => `${fmtDay(m.day)} - ${m.why}`).join('\n'))}">missed ×${all.length} earlier</span>`;
  return '';
};

route(/^\/wo$/, () => {
  const c = co();
  const tab = PREF.get('wo-tab', 'active');
  const filt = { active: (w) => ACTIVE_WO.includes(w.status) || w.status === 'subcontracted', missed: (w) => ACTIVE_WO.includes(w.status) && (w._missed || []).length > 0, invoice: (w) => w.status === 'completed', all: () => true };
  const list = sortBy(vals(c.workorders).filter(filt[tab]), (w) => (w.scheduled ?? 1e9) * 1000 + idNum(w.id));
  const n = (f) => vals(c.workorders).filter(f).length;
  const pc = page('Work orders', `<a class="btn" href="#/planning">▤ Planning board</a>`);
  pc.innerHTML = `<div class="tabs"><a data-tab="active" class="${tab === 'active' ? 'active' : ''}">Active <span class="count">${n(filt.active)}</span></a><a data-tab="missed" class="${tab === 'missed' ? 'active' : ''}">Missed <span class="count ${n(filt.missed) ? 'warn' : ''}">${n(filt.missed)}</span></a><a data-tab="invoice" class="${tab === 'invoice' ? 'active' : ''}">To invoice <span class="count">${n(filt.invoice)}</span></a><a data-tab="all" class="${tab === 'all' ? 'active' : ''}">All</a></div>
    <div class="panel flush">${table(['WO', 'Customer', 'City', 'Job', 'Price', 'Status', 'Date', 'Crew', 'Vehicle', 'Materials', 'Progress', 'Problems'], list.map((w) => {
      const cu = cust(w.customer);
      const v = w.vehicle && c.vehicles[w.vehicle];
      return tr([`<b>${w.id}</b>`, esc(cu.name), esc(cu.city), esc(jobName(w.job)) + (sizeText(w.job, w.qty) ? ` <span class="small muted">· ${esc(sizeText(w.job, w.qty))}</span>` : '') + ((w.bundle || []).length > 1 ? ` <span class="chip" title="${esc('Combined order: ' + w.bundle.join(', '))}">combined</span>` : ''), { r: money(w.price) }, badge(w.status) + ' ' + missedTag(w), w.scheduled != null ? esc(fmtDay(w.scheduled)) : `<span class="muted">promised ${esc(fmtDay(w.promised))}</span>`,
        esc(w.crew.map((e) => emp(e).name.split(' ')[0]).join(', ') || '-'), v ? esc(ST.vehicles[v.type].name) : '-', w.materials_ready ? '✓' : w.po ? 'ordered' : (ST.jobs[w.job].system || ST.jobs[w.job].materials ? '<span class="t-red">no</span>' : '-'),
        `<div class="progress" style="width:70px"><i style="width:${(100 * w.hours_done / w.hours_total) || 0}%"></i></div>`,
        (w._late > 0 ? `<span class="badge late-tag" title="${esc(`Planned ${fmtDay(w.scheduled, true)}: ${w._late} day(s) past the 31 days after the agreed start (${fmtDay(w._agreed, true)}). The customer complains.`)}">+${w._late}d past 31 days</span> ` : '') +
        ((w._blockers || []).length ? `<span class="blocker">${esc(w._blockers[0])}${w._blockers.length > 1 ? ` (+${w._blockers.length - 1})` : ''}</span>` : (w.status === 'completed' ? `<button class="btn sm primary" data-run="invoice ${w.id}">Invoice</button>` : ''))], '#/wo/' + w.id);
    }), { empty: 'No work orders here.' })}</div>`;
  $$('[data-tab]', pc).forEach((a) => { a.onclick = () => { PREF.set('wo-tab', a.dataset.tab); render(); }; });
});

// Date and time picked on a work order but not scheduled yet. Kept while you change the
// crew or the van (each change redraws the page); dropped once the order is (re)scheduled.
const WO_DRAFT = {};
route(/^\/wo\/(WO\d+)$/, (id) => {
  const c = co(); const w = c.workorders[id];
  if (!w) { page('Work order not found'); return; }
  const planned = `${w.scheduled}|${w.start_hour || 0}`;
  if (WO_DRAFT[id] && WO_DRAFT[id].base !== planned) delete WO_DRAFT[id];
  const draft = WO_DRAFT[id] || {};
  const cu = cust(w.customer); const job = ST.jobs[w.job]; const m = prod(w.model);
  const open = ACTIVE_WO.includes(w.status);
  const pc = page(`Work order ${id} ${badge(w.status)} ${missedTag(w)}`, [
    open && !w.po && (job.system || job.materials) ? `<button class="btn" id="orderBtn">🛒 Order materials</button>` : '',
    open ? `<button class="btn" data-run="notify ${id}">✉ Inform customer</button><button class="btn" data-run="brief ${id}">📋 Brief crew</button>` : '',
    w.status === 'in_progress' ? `<button class="btn" data-run="visit ${id}" data-show="modal">👁 Visit site</button>` : '',
    open ? `<button class="btn" id="rentBtn">🗓 Rent for this job</button>` : '',
    ['planning', 'scheduled'].includes(w.status) ? `<button class="btn" id="rfqBtn">⇄ Subcontract / RFQ</button><button class="btn danger" data-run="cancel ${id}" data-confirm="Cancel work order ${id}? The customer will not be happy.">Cancel</button>` : '',
    w.status === 'completed' ? `<button class="btn primary" data-run="invoice ${id}">€ Send invoice</button>` : '',
    `<button class="btn" data-run="plan ${id}" data-show="modal" data-title="Plan ${id}">Checklist (text)</button>`].join(''), `<a href="#/wo">Work orders</a> › ${id}`);
  const techs = vals(c.employees).filter((e) => e.role !== 'office');
  const days = workdays(S.day + (isWeekend(S.day) ? 0 : 1), 1)[0];
  const rfqs = vals(c.rfqs).filter((r) => r.wo === id);
  const blockers = w._blockers || [];
  const rq = w.resched && w.resched.status === 'open' ? w.resched : null;
  const hh = (h) => String(8 + (h || 0)).padStart(2, '0') + ':00';
  pc.innerHTML = `${rq ? `<div class="panel req-banner"><div class="panel-head"><h2>📅 The customer asks for another ${rq.kind === 'date' ? 'date' : 'time'}</h2></div>
      <p>${esc(cu.contact)}: “${esc(rq.why.charAt(0).toUpperCase() + rq.why.slice(1))}.” Planned now: <b>${esc(fmtDay(w.scheduled))} ${hh(w.start_hour)}</b> → asked: <b>${esc(fmtDay(rq.day))} ${hh(rq.hour)}</b>.</p>
      ${((c._swaps || {})[id] || []).length ? `<p class="small">${(c._swaps[id]).map((o) => `<b>${esc(o)}</b> (${esc(cust(c.workorders[o].customer).name)})`).join(', ')} is planned at that time and takes just as long. You can swap the two time slots; both customers and crews are informed.</p>` : ''}
      <div class="flex">${((c._swaps || {})[id] || []).map((o) => `<button class="btn orange" data-run="reschedule ${id} swap ${o}" data-confirm="Swap ${id} and ${o}? ${id} moves to ${esc(fmtDay(rq.day))} ${hh(rq.hour)} and ${o} takes the old time. Both customers and crews get a message.">⇄ Swap with ${o}</button>`).join('')}<button class="btn primary" data-run="reschedule ${id} accept">Accept ${esc(fmtDay(rq.day))} ${hh(rq.hour)}</button><button class="btn" id="rqOther">Offer another date…</button><button class="btn danger" data-run="reschedule ${id} decline">Decline</button></div>
      <p class="small muted">Saying yes makes the customer happier; saying no, or not answering before the planned day, costs satisfaction.</p></div>` : ''}<div class="grid2">
    <div><div class="panel"><div class="panel-head"><h2>${esc(job.name)}</h2><div class="actions"><b>${money(w.price)}</b> <span class="muted small">excl. VAT</span></div></div>
      <div class="kv wide"><div>Customer</div><div><a href="#/customers/${cu.id}">${esc(cu.name)}</a> · ${esc(cu.contact)} · ${esc(cu.phone)}</div><div>Address</div><div>${esc(cu.street)}, ${esc(cu.city)} (${c._distances[cu.city]} km)</div>
      <div>Site</div><div>${esc(cu.building || '-')}${cu.floor ? ', floor ' + cu.floor : ''}${cu.centre ? ', city centre' : ''}</div>
      ${sizeText(w.job, w.qty) ? `<div>Size</div><div>${esc(sizeText(w.job, w.qty))}</div>` : ''}
      ${(w.bundle || []).length > 1 ? `<div>Combined order</div><div>${w.bundle.map((x) => x === id ? `<b>${x}</b>` : `<a href="#/wo/${x}">${x}</a> ${esc(c.workorders[x] ? jobName(c.workorders[x].job) : '')}`).join(' · ')}<br><span class="small muted">One quote (${esc(w.quote || '')}) for these jobs; each is planned and invoiced on its own.</span></div>` : ''}
      <div>System</div><div>${m ? `${esc(m.name)} ×${w.qty} ${m.status !== 'active' ? badge(m.status === 'eol' ? 'warning' : 'cancelled', m.status === 'eol' ? 'end of life' : 'discontinued') : ''}` : '-'}</div>
      <div>Promised start</div><div>${esc(fmtDay(w.agreed != null ? w.agreed : w.promised, true))}<br><span class="small ${w.scheduled != null && w.scheduled > (w.agreed != null ? w.agreed : w.promised) + 31 ? 't-red' : 'muted'}">customer accepts a start until ${esc(fmtDay((w.agreed != null ? w.agreed : w.promised) + 31, true))}</span></div><div>Labour</div><div>${w.hours_done.toFixed(1)} of ${w.hours_total} h${w.overtime ? ` <span class="chip" title="Overtime worked to keep the job in its planned time (paid at 125%)">${w.overtime} h overtime</span>` : ''} · crew of ${job.crew}+ · cargo class ${job.cargo}</div>
      <div>Materials</div><div>${w.materials_ready ? '✓ on site' : w.po ? `ordered (${esc(w.po)}${c.pos[w.po] ? ', arrives ' + esc(fmtDay(c.pos[w.po].arrival)) : ''})` : (job.system || job.materials ? '<span class="t-red">not ordered</span>' : 'none needed')}</div>
      <div>Customer informed</div><div>${w.informed ? '✓' : '<span class="t-yellow">not yet</span>'}</div><div>Crew briefed</div><div>${w.briefed ? '✓' : '<span class="t-yellow">not yet</span>'}</div>
      ${w.sub ? `<div>Subcontracted to</div><div>${esc(w.sub.by)} for ${money(w.sub.price)}</div>` : ''}${w.invoice ? `<div>Invoice</div><div>${esc(w.invoice)}</div>` : ''}${w.satisfaction != null ? `<div>Satisfaction</div><div>${meter(w.satisfaction)}</div>` : ''}</div>
      <div class="progress" style="margin-top:12px"><i style="width:${(100 * w.hours_done / w.hours_total) || 0}%"></i></div></div>
      <div class="panel"><div class="panel-head"><h2>Checklist</h2></div><ul class="checklist">
        ${open ? (blockers.length ? blockers.map((b) => `<li class="no">${esc(b)}</li>`).join('') : '<li>Everything is ready for work</li>') : `<li>${esc(w.status)}</li>`}
        ${open && !w.informed ? '<li class="no">Customer not informed of the date</li>' : ''}${open && !w.briefed ? '<li class="no">Crew not briefed</li>' : ''}</ul></div>
      ${(w.missed || []).length ? `<div class="panel missed-panel"><div class="panel-head"><h2>Missed planning ${missedTag(w)}</h2>${open && (w._missed || []).length ? `<div class="actions"><button class="btn sm primary" data-run="schedule ${id} first">Replan at first free time</button></div>` : ''}</div>
        ${table(['Planned day', 'Time', 'Why the work did not happen', ''], sortBy(w.missed, (m) => -m.day).map((m) => tr([esc(fmtDay(m.day)), String(8 + m.hour).padStart(2, '0') + ':00', esc(m.why), (w._missed || []).includes(m) || (w._missed || []).some((x) => x.day === m.day && x.why === m.why) ? '<span class="badge missed">open</span>' : '<span class="badge missed-old">replanned</span>'])))}</div>` : ''}
      ${rfqs.length ? `<div class="panel"><h2>Requests for quotation</h2>${table(['RFQ', 'Company', 'Status', 'Price', 'Start', 'Valid until', ''], rfqs.map((r) => tr([r.id, esc(r.name), badge(r.status), { r: r.price ? money(r.price) : '-' }, r.start != null ? esc(fmtDay(r.start)) : '-', r.valid_until != null ? esc(fmtDay(r.valid_until)) : '-',
        r.status === 'quoted' ? `<button class="btn sm ok" data-run="rfq accept ${r.id}">Accept</button> <button class="btn sm" data-run="rfq decline ${r.id}">Decline</button>` : ''])))}</div>` : ''}
    </div>
    <div>${open ? `<div class="panel"><div class="panel-head"><h2>Planning</h2></div>
      <div class="form-grid"><label class="f"><span>Start date</span><input type="date" id="woDate" value="${draft.date || isoDay(w.scheduled != null ? w.scheduled : Math.max(w.promised, days))}"></label><label class="f"><span>Start time</span><select id="woTime">${[0, 1, 2, 3, 4, 5, 6, 7].map((h) => `<option value="${8 + h}:00" ${(draft.time ? draft.time === `${8 + h}:00` : h === (w.start_hour || 0)) ? 'selected' : ''}>${String(8 + h).padStart(2, '0')}:00</option>`).join('')}</select></label>
      <label class="f"><span>Vehicle</span><select id="woVeh"><option value="">(none)</option>${vals(c.vehicles).map((v) => `<option value="${v.id}" ${v.id === w.vehicle ? 'selected' : ''}>${v.id} ${esc(ST.vehicles[v.type].name)} (cargo ${ST.vehicles[v.type].cargo}${ST.vehicles[v.type].electric ? ', electric' : ''})${v.rental_until != null ? (v.for_wo ? ' - rented for ' + v.for_wo : ' - rented') : ''}</option>`).join('')}</select></label></div>
      <div class="flex" style="margin-bottom:12px"><button class="btn primary" id="woSched">${w.scheduled != null ? 'Move' : 'Schedule'}</button><button class="btn" data-run="schedule ${id} first">First free time</button><span class="small muted">${w._hours} working hour(s) with ${w.crew.length || ST.jobs[w.job].crew} ${(w.crew.length || ST.jobs[w.job].crew) > 1 ? 'people' : 'person'} (${w.hours_total - Math.round(w.hours_done)} h of work${w.crew.length > 1 ? ' shared out' : ''}).${(w._slots || []).length ? ` Planned ${esc(fmtDay(w._slots[0][0]))} ${String(8 + w._slots[0][1]).padStart(2, '0')}:00 until ${esc(fmtDay(w._slots[w._slots.length - 1][0]))} ${String(8 + w._slots[w._slots.length - 1][2]).padStart(2, '0')}:00.` : ''}</span></div>
      <div class="section-title">Crew</div><div class="crew-pick">${techs.map((e) => {
        const on = w.crew.includes(e.id); const other = e._busy.filter((x) => x !== id);
        const way = (w.travel || {})[e.id] || 'van';
        const trav = on && e.role === 'apprentice' ? `<select class="travel-sel" data-travel="${e.id}" title="How the apprentice gets to the job">${[['van', '🚐 In the van'], ['public', '🚆 Public transport'], ['own', '🚗 Own transport']].map(([k, l]) => `<option value="${k}" ${k === way ? 'selected' : ''}>${l}</option>`).join('')}</select>` : '';
        return `<label class="${on ? 'on' : ''}"><input type="checkbox" data-crew="${e.id}" ${on ? 'checked' : ''}><span><b>${esc(e.name)}</b><br><span class="small muted">${esc(e.role)} · ${stars(e.skill)}</span>${trav}</span><span class="small ${other.length ? 't-yellow' : 'muted'}">${e.training ? 'training' : e.status !== 'active' ? esc(e.status) : other.length ? `<span title="${esc(other.join(', '))}">${other.slice(0, 3).join(', ')}${other.length > 3 ? ` +${other.length - 3} more` : ''}</span>` : 'free'}</span></label>`;
      }).join('')}</div>${(() => { const veh = w.vehicle && c.vehicles[w.vehicle]; if (!veh) return ''; const seats = ST.vehicles[veh.type].seats;
        const riders = w.crew.filter((e) => c.employees[e] && !(c.employees[e].role === 'apprentice' && (w.travel || {})[e] && w.travel[e] !== 'van')).length;
        const alone = w.crew.length - riders;
        return `<p class="small ${riders > seats ? 't-red' : 'muted'}" style="margin:6px 0 0">In the van: ${riders} of ${seats} seats${alone ? ` · ${alone} on their own way` : ''}.${riders > seats ? ' Too many for the van: send an apprentice by public or own transport, or use a bigger van.' : ' Apprentices can go by public transport (ticket, slower) or own transport (mileage allowance), so more people fit on a job.'}</p>`; })()}
      ${m ? `<div class="section-title">System</div><div class="flex"><select id="woModel">${vals(S.world.products).filter((p) => p.category === m.category && (p.status !== 'discontinued' || p._left >= w.qty || p.id === m.id)).map((p) => `<option value="${p.id}" ${p.id === w.model ? 'selected' : ''}>${esc(p.name)} - ${money(p._price)}</option>`).join('')}</select><button class="btn" id="woModelBtn">Change</button></div>` : ''}
      </div>` : ''}
      <div class="map-box">${miniCityMap(cu)}</div></div></div>`;
  $$('[data-crew]', pc).forEach((cb) => { cb.onchange = () => run(cb.checked ? `assign ${id} +${cb.dataset.crew}` : `unassign ${id} ${cb.dataset.crew}`); });
  $$('[data-travel]', pc).forEach((sel) => { sel.onclick = (e) => e.stopPropagation(); sel.onchange = () => run(`travel ${id} ${sel.dataset.travel} ${sel.value}`); });
  const keep = () => { WO_DRAFT[id] = { date: $('#woDate').value, time: $('#woTime').value, base: planned }; };
  if ($('#woDate')) { $('#woDate').onchange = keep; $('#woTime').onchange = keep; }
  if ($('#woSched')) $('#woSched').onclick = () => { const lines = []; const v = $('#woVeh').value; if (v && v !== w.vehicle) lines.push(`vehicle ${id} ${v}`); lines.push(`schedule ${id} ${euDate($('#woDate').value)} ${$('#woTime').value}`); run(lines); };
  if ($('#woVeh')) $('#woVeh').onchange = (e) => { if (e.target.value) run(`vehicle ${id} ${e.target.value}`); };
  if ($('#woModelBtn')) $('#woModelBtn').onclick = () => run(`model ${id} ${$('#woModel').value}`);
  if ($('#orderBtn')) $('#orderBtn').onclick = async () => { const v = await supplierForm('Order materials for ' + id, w.model, w.qty); if (v) run(`order ${id}${supArg(v)}`); };
  if ($('#rfqBtn')) $('#rfqBtn').onclick = () => rfqDialog(id);
  if ($('#rqOther')) $('#rqOther').onclick = async () => {
    const v = await form('Offer another date to ' + cu.name, [{ name: 'd', label: 'Date', type: 'date', value: isoDay(rq.day) },
      { name: 't', label: 'Start time', type: 'select', value: hh(rq.hour), options: [0, 1, 2, 3, 4, 5, 6, 7].map((h) => [hh(h), hh(h)]) }], 'Send', 'The customer agrees to your date, but only the date and time they asked for makes them happier.');
    if (v) run(`reschedule ${id} ${euDate(v.d) || v.d} ${v.t}`);
  };
  if ($('#rentBtn')) $('#rentBtn').onclick = () => {
    const missing = (w._blockers || []).join(' ');
    const tool = Object.keys(ST.tools).find((k) => missing.includes(ST.tools[k].name));
    const van = sortBy(Object.entries(ST.vehicles).filter(([, v]) => v.cargo >= job.cargo), ([, v]) => v.rent)[0];
    const st = w.scheduled != null ? w.scheduled : Math.max(S.day, w.promised);
    rentDialog(tool ? 'tool:' + tool : 'vehicle:' + van[0], st, w._end != null ? w._end : st + Math.max(0, (w._days || 1) - 1), `For ${id}: ${esc(jobName(w.job))}, needs cargo class ${job.cargo}. A van rented here goes on ${id}.`, id);
  };
});
async function rfqDialog(woId) {
  const c = co(); const w = c.workorders[woId]; const f = ST.jobs[w.job].field;
  const subs = vals(S.world.contractors).filter((s) => s.fields.includes(f));
  const others = S.companies.filter((x) => !x.mine && x.fields.includes(f));
  const sisters = S.companies.filter((x) => x.mine && x.id !== c.id && x.fields.includes(f));
  const m = modal({ title: 'Ask for a quote for ' + woId, wide: true, body: `<p class="muted">Ask contractors or other companies what they would charge to do this job for you. When you accept, they do the work and send you their invoice; your customer still pays you.</p>
    <h3>Contractors (${esc(fieldName(f))})</h3>${table(['', 'Name', 'City', 'Quality', 'On time', ''], subs.map((s) => tr([s.id, esc(s.name), esc(s.city), stars(s.quality), Math.round(s.reliability * 100) + '%', `<button class="btn sm primary" data-ask="${s.id}">Ask for quote</button>`])), { empty: 'No contractor does this kind of work.' })}
    ${others.length ? `<h3 style="margin-top:14px">Other players' companies</h3>${table(['', 'Name', 'Owner', 'City', ''], others.map((x) => tr([x.id, esc(x.name), esc(x.owner_name), esc(x.hq), `<button class="btn sm primary" data-ask="${x.id}">Ask for quote</button>`])))}` : ''}
    ${sisters.length ? `<h3 style="margin-top:14px">Your own companies</h3>${table(['', 'Name', ''], sisters.map((x) => tr([x.id, esc(x.name), `<button class="btn sm" data-sub="${x.id}">Hand over</button>`])))}` : ''}`, buttons: [{ label: 'Close' }] });
  $$('[data-ask]', m.el).forEach((b) => { b.onclick = () => { m.close(); run(`rfq ${woId} ${b.dataset.ask}`); }; });
  $$('[data-sub]', m.el).forEach((b) => { b.onclick = () => { m.close(); run(`subcontract ${woId} ${b.dataset.sub}`); }; });
}

// ================================================================ PLANNING BOARD
route(/^\/planning$/, () => {
  const c = co();
  const H = 8; const clock = (h) => String(8 + h).padStart(2, '0') + ':00';
  const start = PREF.get('plan-offset', 0);
  const days = workdays(S.day + start, isPhone() ? 1 : 5);      // a phone shows one day at a time
  // technicians first, each followed by the apprentices who work with them
  const all = vals(c.employees).filter((e) => e.role !== 'office');
  const techs = [];
  all.filter((e) => e.role !== 'apprentice').forEach((t) => { techs.push(t, ...all.filter((a) => a.role === 'apprentice' && a.mentor === t.id)); });
  all.filter((a) => a.role === 'apprentice' && !techs.includes(a)).forEach((a) => techs.push(a));
  const wos = vals(c.workorders).filter((w) => ACTIVE_WO.includes(w.status));
  const pool = wos.filter((w) => w.scheduled == null);
  const unit = isPhone() ? 'Day' : 'Week';
  const pc = page('Planning board', `<button class="btn" data-run="rebalance" data-confirm="Rebalance the agenda? Jobs move forward back to back (customers get their new appointment) and missing vans and equipment are rented for the planned days." title="Close the gaps and rent what the jobs need">⇤ Rebalance</button><button class="btn" id="plPrev">‹ ${unit}</button><button class="btn" id="plToday">Today</button><button class="btn" id="plNext">${unit} ›</button>`);
  const slotsOn = (w, d) => (w._slots || []).filter((s) => s[0] === d);
  const appt = (w, s) => {
    const late = w._mat != null && w._mat > s[0];
    const tip = `${w.id} ${clock(s[1])}-${clock(s[2])}\n${jobName(w.job)} - ${cust(w.customer).name}, ${cust(w.customer).city}\nCrew: ${w.crew.map((x) => (c.employees[x] || {}).name || x).join(', ') || '-'} · van ${w.vehicle || '-'}${w._mat != null ? `\nMaterials expected ${fmtDay(w._mat)}` : ''}${(w._blockers || []).length ? '\n! ' + w._blockers.join('\n! ') : ''}`;
    return `<div class="appt s-${w.status} ${(w._blockers || []).length ? 'blocked' : ''} ${late ? 'mat-late' : ''}" draggable="true" data-wo="${w.id}" style="left:${(s[1] / H) * 100}%;width:${((s[2] - s[1]) / H) * 100}%" title="${esc(tip)}"><span class="tm">${w.id}</span> <span class="hrs">${clock(s[1]).slice(0, 2)}-${clock(s[2]).slice(0, 2)}</span><br>${esc(cust(w.customer).city)}${late ? ' 📦' : ''}</div>`;
  };
  const track = (inner, attrs) => `<td class="cell" ${attrs}><div class="track">${inner}</div></td>`;
  // deliveries: purchase orders on their promised day (late ones on today), rentals on their first day
  const deliveries = (d) => {
    const out = [];
    vals(c.pos).filter((p) => p.status === 'ordered').forEach((p) => {
      const late = p.promised < S.day; const on = late ? S.day : p.promised;
      if (on === d) out.push(`<div class="dlv ${late ? 'late' : ''} ${p.wo ? '' : 'stock'}" title="${esc(`${p.id} from ${p.supplier}: ${p.name} x${p.qty}${p.wo ? ' for ' + p.wo : ' for stock'}${late ? '\nLate: promised ' + fmtDay(p.promised) : ''}`)}">📦 ${esc(p.wo || 'stock')} · ${esc((p.name || '').slice(0, 18))}</div>`);
    });
    vals(c.vehicles).filter((v) => v.status === 'reserved' && v.rental_from === d).forEach((v) => out.push(`<div class="dlv rent" title="Rental ${v.id} delivered">🚐 ${v.id} rental</div>`));
    vals(c.vehicles).filter((v) => v.status === 'ordered').forEach((v) => { const p = vals(c.pos).find((x) => x.vehicle === v.id && x.status === 'ordered'); if (p && Math.max(p.promised, S.day) === d && !out.some((o) => o.includes(p.id))) out.push(`<div class="dlv" title="New vehicle ${v.id}">🚐 ${v.id}</div>`); });
    vals(c.tool_rentals).filter((r) => r.status === 'booked' && r.start === d).forEach((r) => out.push(`<div class="dlv rent" title="Rental ${r.id}">🔧 ${esc(ST.tools[r.tool].name)}</div>`));
    return out.join('');
  };
  const hourHead = `<div class="hours">${[0, 2, 4, 6].map((h) => `<span style="left:${(h / H) * 100}%">${8 + h}</span>`).join('')}</div>`;
  pc.innerHTML = `<p class="small muted" style="margin-top:-6px">A working day has 8 hours (08:00-16:00). A job takes its work hours divided by the number of people on it. ${isPhone() ? 'Tap a job to plan it: choose the day, start time, crew and van on its work order. One van can do several jobs a day, one after another. 📦 marks a job whose materials arrive later.' : `Drag a work order onto an employee at the hour it should start; a person or van that is already planned at that time cannot be planned again. One van can do several jobs a day, one after another. Drop a planned job on an apprentice to add them to the crew. 📦 marks a job whose materials arrive later.`}</p>
  <div class="plan-wrap"><div class="plan-pool"><div class="ph">To plan (${pool.length})</div>
    ${pool.length ? sortBy(pool, (w) => w.promised).map((w) => `<div class="pool-card s-planning" draggable="true" data-wo="${w.id}"><div class="t">${w.id} · ${esc(jobName(w.job))}</div><div>${esc(cust(w.customer).name)}, ${esc(cust(w.customer).city)}</div><div class="muted">promised ${esc(fmtDay(w.promised))} · ${w.hours_total} h work · ${w._hours} h with ${w.crew.length || ST.jobs[w.job].crew} ${(w.crew.length || ST.jobs[w.job].crew) > 1 ? 'people' : 'person'}</div>${w._mat != null ? `<div class="mat">📦 materials ${esc(fmtDay(w._mat))}</div>` : ''}${(w._blockers || []).filter((b) => !/not scheduled|no crew|vehicle|materials not delivered/i.test(b)).slice(0, 1).map((b) => `<div class="blocker">${esc(b)}</div>`).join('')}</div>`).join('') : '<div class="empty">Everything is planned.</div>'}</div>
    <div class="board hourly"><table><thead><tr><th style="width:150px">Employee</th>${days.map((d) => `<th class="${d === S.day ? 'today' : ''}">${WD[dayDate(d).getUTCDay()]} ${dayDate(d).getUTCDate()} ${MON[dayDate(d).getUTCMonth()]}${hourHead}</th>`).join('')}</tr></thead><tbody>
    <tr class="dlv-row"><td class="mech">Deliveries<span class="small">materials, stock, vans and rentals</span></td>${days.map((d) => `<td class="cell dl ${d === S.day ? 'today' : ''}">${deliveries(d)}</td>`).join('')}</tr>
    ${techs.map((e) => `<tr class="${e.role === 'apprentice' ? 'appr' : ''}"><td class="mech">${esc(e.name)}<span class="small">${esc(e.role)}<br>${stars(e.skill)}${e.role === 'apprentice' && c.employees[e.mentor] ? `<br>with ${esc(c.employees[e.mentor].name)}` : ''}</span></td>${days.map((d) => {
      const train = e.training && d >= e.training.start && d <= e.training.end;
      const away = e.status !== 'active' || (e.leaving != null && d >= e.leaving);
      const inner = train ? `<div class="appt absence" style="left:0;width:100%">training</div>` : away ? `<div class="appt absence" style="left:0;width:100%">${esc(e.status === 'active' ? 'left' : e.status)}</div>` : '';
      return track(inner + wos.filter((w) => w.crew.includes(e.id)).map((w) => slotsOn(w, d).map((s) => appt(w, s)).join('')).join(''), `data-emp="${e.id}" data-day="${d}" ${d === S.day ? 'data-today="1"' : ''}`);
    }).join('')}</tr>`).join('')}
    <tr><td class="mech">Not assigned<span class="small">planned without crew</span></td>${days.map((d) => track(wos.filter((w) => !w.crew.length).map((w) => slotsOn(w, d).map((s) => appt(w, s)).join('')).join(''), `data-day="${d}"`)).join('')}</tr>
    </tbody></table></div></div>
    <div class="legend small"><span><i class="lg s-scheduled"></i>planned</span><span><i class="lg s-in_progress"></i>in progress</span><span><i class="lg blocked"></i>problem</span><span><i class="lg dl"></i>delivery for a job</span><span><i class="lg dl stock"></i>delivery for stock</span><span><i class="lg dl late"></i>delivery late</span><span><i class="lg dl rent"></i>rental arrives</span></div>
    <div class="panel" style="margin-top:14px"><h2>Vans</h2>${table(['Vehicle', 'Type', 'Cargo', ...days.map((d) => `${WD[dayDate(d).getUTCDay()]} ${dayDate(d).getUTCDate()}`)], vals(c.vehicles).map((v) => tr([v.id, esc(ST.vehicles[v.type].name), ST.vehicles[v.type].cargo,
      ...days.map((d) => { const jobs = sortBy(wos.filter((w) => w.vehicle === v.id).flatMap((w) => slotsOn(w, d).map((s) => [s[1], `${w.id} ${clock(s[1]).slice(0, 2)}-${clock(s[2]).slice(0, 2)}`])), (x) => x[0]); return jobs.length ? jobs.map((x) => `<span class="chip">${x[1]}</span>`).join(' ') : '<span class="muted">-</span>'; })])))}</div>`;
  const step = (dir) => {
    if (!isPhone()) return start + 7 * dir;
    let d = days[0] + dir; while (isWeekend(d)) d += dir;
    return d - S.day;
  };
  $('#plPrev').onclick = () => { PREF.set('plan-offset', Math.max(0, step(-1))); render(); };
  $('#plNext').onclick = () => { PREF.set('plan-offset', step(1)); render(); };
  $('#plToday').onclick = () => { PREF.set('plan-offset', 0); render(); };
  $$('[draggable][data-wo]', pc).forEach((el) => {
    el.addEventListener('dragstart', (e) => { const from = el.closest('td.cell'); e.dataTransfer.setData('text/plain', el.dataset.wo + '|' + ((from && from.dataset.emp) || '')); e.dataTransfer.effectAllowed = 'move'; });
    el.addEventListener('click', () => { location.hash = '#/wo/' + el.dataset.wo; });
  });
  // drop a planned job back on 'To plan': it is taken off the planning and its rentals are cancelled
  const poolEl = $('.plan-pool', pc);
  if (poolEl) {
    poolEl.addEventListener('dragover', (e) => { e.preventDefault(); poolEl.classList.add('over'); });
    poolEl.addEventListener('dragleave', () => poolEl.classList.remove('over'));
    poolEl.addEventListener('drop', (e) => {
      e.preventDefault(); poolEl.classList.remove('over');
      const [woId] = e.dataTransfer.getData('text/plain').split('|'); const w = c.workorders[woId];
      if (!w || w.scheduled == null) return;
      if (w.status === 'in_progress') { toast('Work has started; it cannot go back to To plan.', 'error'); return; }
      run(`unplan ${woId}`);
    });
  }
  $$('td.cell[data-day]', pc).forEach((td) => {
    const tr = $('.track', td);
    const hourAt = (e) => { const r = tr.getBoundingClientRect(); return Math.max(0, Math.min(H - 1, Math.floor(((e.clientX - r.left) / r.width) * H))); };
    td.addEventListener('dragover', (e) => { e.preventDefault(); td.classList.add('over'); tr.style.setProperty('--hl', (hourAt(e) / H) * 100 + '%'); });
    td.addEventListener('dragleave', () => td.classList.remove('over'));
    td.addEventListener('drop', (e) => {
      e.preventDefault(); td.classList.remove('over');
      const [woId, from] = e.dataTransfer.getData('text/plain').split('|'); const w = c.workorders[woId]; if (!w) return;
      const to = td.dataset.emp; const toE = to && c.employees[to];
      let crew = w.crew.slice();
      if (toE && !crew.includes(to)) {
        if (toE.role === 'apprentice' || !crew.length) crew.push(to);
        else crew = [...crew.filter((x) => x !== from && !(from && c.employees[x] && c.employees[x].mentor === from)), to];
      }
      if (w.status === 'in_progress') { if (crew.join() !== w.crew.join()) run(`assign ${woId} ${crew.join(' ')}`); else toast('Work has started; you can only change the crew.', 'error'); return; }
      let h = hourAt(e);
      if (+td.dataset.day === S.day && td.dataset.today) h = Math.max(h, 0);
      run(`book ${woId} ${isoDay(+td.dataset.day)} ${clock(h)} crew=${crew.join(',')} vehicle=${w.vehicle || 'auto'}`);
    });
  });
});

// ================================================================ RENTALS
/* Rent a van or a piece of equipment between two dates. what = 'vehicle:<type>' or 'tool:<id>'. */
async function rentDialog(what = '', start = null, end = null, intro = '', forWo = '') {
  const s = start != null ? start : S.day; const e = end != null ? end : s + 4;
  const opts = [...Object.entries(ST.vehicles).map(([k, v]) => [`vehicle:${k}`, `Van: ${v.name} - ${money(v.rent)}/day (cargo ${v.cargo}${v.electric ? ', electric' : ''})`]),
    ...Object.entries(ST.tools).map(([k, t]) => [`tool:${k}`, `Equipment: ${t.name} - ${money(t.rent)}/day`])];
  const v = await form('Rent a van or equipment', [{ name: 'what', label: 'What', type: 'select', wide: true, options: opts, value: what || opts[0][0] },
    { name: 'from', label: 'From (first day)', type: 'date', value: isoDay(s) }, { name: 'to', label: 'Until (last day)', type: 'date', value: isoDay(Math.max(s, e)) }], 'Rent',
    (intro ? intro + '<br>' : '') + 'It is delivered on the first day and collected after the last day. You pay per day while you have it; cancelling before the first day is free.');
  if (!v) return;
  const [kind, key] = v.what.split(':');
  const fw = forWo ? ` for=${forWo}` : '';
  const ef = euDate(v.from) || v.from, et = euDate(v.to) || v.to;
  run(kind === 'tool' ? `rent tool ${key} ${ef} ${et}${fw}` : `rent ${key} ${ef} ${et}${fw}`);
}
const forLink = (wo) => (wo ? `<a href="#/wo/${wo}">${wo}</a>` : '<span class="muted">-</span>');
function rentalsPanel(c) {
  const rows = [];
  vals(c.vehicles).filter((v) => v.rental_until != null).forEach((v) => rows.push(tr([v.id, `<b>${esc(ST.vehicles[v.type].name)}</b>`, esc(fmtDay(v.rental_from != null ? v.rental_from : v.bought)), esc(fmtDay(v.rental_until - 1)), { r: money(ST.vehicles[v.type].rent) + '/day' }, forLink(v.for_wo),
    v.status === 'reserved' ? badge('scheduled', 'booked') : badge('active', 'rented'),
    `<button class="btn sm" data-run="rent cancel ${v.id}" data-confirm="${v.status === 'reserved' ? 'Cancel this booking (free)?' : 'Return it at the end of today?'}">${v.status === 'reserved' ? 'Cancel' : 'Return'}</button>`])));
  vals(c.tool_rentals).filter((r) => ['booked', 'active'].includes(r.status)).forEach((r) => rows.push(tr([r.id, `<b>${esc(ST.tools[r.tool].name)}</b>`, esc(fmtDay(r.start)), esc(fmtDay(r.end)), { r: money(r.rate) + '/day' }, forLink(r.for_wo),
    r.status === 'booked' ? badge('scheduled', 'booked') : badge('active', 'rented'),
    `<button class="btn sm" data-run="rent cancel ${r.id}" data-confirm="${r.status === 'booked' ? 'Cancel this booking (free)?' : 'Return it at the end of today?'}">${r.status === 'booked' ? 'Cancel' : 'Return'}</button>`])));
  return `<div class="panel"><div class="panel-head"><h2>Rentals</h2><div class="actions"><button class="btn sm primary" data-rentnew>＋ Rent between dates</button></div></div>${table(['ID', 'What', 'From', 'Until', 'Rent', 'For', 'Status', ''], rows, { empty: 'Nothing rented. Rent a van or equipment for the days you need it.' })}</div>`;
}
function wireRentals(root) { $$('[data-rentnew]', root).forEach((b) => { b.onclick = () => rentDialog(); }); }

// ================================================================ PURCHASING
route(/^\/purchasing$/, () => {
  const c = co();
  const tab = PREF.get('shop-tab', 'products');
  const pc = page('Purchasing');
  let body = '';
  const supOpts = (kind) => Object.entries(ST.suppliers).filter(([, s]) => s.sells === kind).map(([k, s]) => `<option value="${k}">${esc(s.name)}</option>`).join('');
  if (tab === 'products') {
    const cat = PREF.get('shop-cat', '');
    const list = sortBy(vals(S.world.products).filter((m) => (m.status !== 'discontinued' || m._left > 0) && (!cat || m.category === cat)), (m) => (m.status === 'discontinued' ? '1' : '0') + m.category + m.name);
    body = `<div class="toolbar"><select id="catSel" style="max-width:260px"><option value="">All systems</option>${Object.entries(ST.categories).map(([k, v]) => `<option value="${k}" ${k === cat ? 'selected' : ''}>${esc(v.name)}</option>`).join('')}</select><span class="small muted">Every supplier has its own stock: Buy shows who has it on the shelf and how fast they deliver.</span></div>
      <div class="panel flush">${table(['Model', 'System', 'Brand', 'Price', 'Factory lead', 'Status', 'In stock', ''], list.map((m) => tr([`<b>${esc(m.name)}</b> <span class="muted small">${m.id}</span>`, esc(ST.categories[m.category].name), esc(m.brand), { r: money(m._price) }, m.lead + ' days',
        m.status === 'eol' ? badge('warning', 'end of life ' + fmtDay(m.discontinue_day)) : m.status === 'discontinued' ? badge('lost', `discontinued · last ${m._left} at suppliers`) : badge('active'), c.inventory[m.id] || 0, `<button class="btn sm" data-buy="product ${m.id}">Buy</button>`])))}</div>`;
  } else if (tab === 'tools') {
    body = `<div class="toolbar"><span class="small muted">Supplier:</span><select id="supSel" style="max-width:240px">${supOpts('tools')}</select></div><div class="panel flush">${table(['Tool', 'Price', 'Delivery', 'Rent / day', 'You have', ''], Object.entries(ST.tools).map(([k, t]) => tr([`<b>${esc(t.name)}</b>`, { r: money(t.price) }, t.days + ' days', { r: money(t.rent) }, { r: c.tools[k] || 0 }, `<button class="btn sm" data-buy="tool ${k}">Buy</button> <button class="btn sm" data-rentt="${k}">Rent</button>`])))}</div>${rentalsPanel(c)}`;
  } else if (tab === 'vehicles') {
    body = `<div class="panel flush">${table(['Vehicle', 'Price', 'Delivery', 'Seats', 'Cargo', 'Electric', 'Per month', 'Rent / day', ''], Object.entries(ST.vehicles).map(([k, v]) => tr([`<b>${esc(v.name)}</b>`, { r: money(v.price) }, Math.round(v.days / 7) + ' weeks', v.seats, v.cargo, v.electric ? 'yes' : 'no', { r: money(v.monthly) }, { r: money(v.rent) },
      `<button class="btn sm" data-buy="vehicle ${k}" data-qty="1">Buy</button> <button class="btn sm" data-rent="${k}">Rent</button>`])))}</div>${rentalsPanel(c)}`;
  } else {
    // purchases and rentals together; a rental booked from a work order shows that work order under For
    const rows = vals(c.pos).map((p) => [p.ordered, idNum(p.id), tr([p.id, esc(p.name || p.item), p.qty, esc(p.supplier), { r: money(p.cost) }, esc(fmtDay(p.ordered)), esc(fmtDay(p.arrival > S.day && p.status === 'ordered' ? p.promised : p.arrival)), p.wo ? forLink(p.wo) : p.kind === 'vehicle' ? esc(p.vehicle || 'fleet') : p.kind === 'tool' ? 'equipment' : 'stock',
      badge(p.status) + (p.pay_on_delivery ? (p.paid ? ` <span class="small muted">paid ${esc(fmtDay(p.paid_day))}</span>` : ` <span class="small t-yellow" title="You pay when it is delivered">pay ${money(p.pay_on_delivery)} on delivery</span>`) : '')])]);
    vals(c.vehicles).filter((v) => v.rental_until != null).forEach((v) => { const t = ST.vehicles[v.type]; const from = v.rental_from != null ? v.rental_from : v.bought;
      rows.push([v.bought, idNum(v.id), tr([v.id, `${esc(t.name)} <span class="chip">rental</span>`, 1, 'Rental', { r: money(t.rent * (v.rental_until - from)) }, esc(fmtDay(v.bought)), esc(fmtDay(from)) + ' - ' + esc(fmtDay(v.rental_until - 1)), v.for_wo ? forLink(v.for_wo) : 'company', v.status === 'reserved' ? badge('scheduled', 'booked') : badge('active', 'rented')])]); });
    vals(c.tool_rentals).filter((r) => r.status !== 'cancelled').forEach((r) => {
      rows.push([r.booked, idNum(r.id), tr([r.id, `${esc(ST.tools[r.tool].name)} <span class="chip">rental</span>`, r.qty || 1, 'Rental', { r: money(r.rate * (r.end - r.start + 1)) }, esc(fmtDay(r.booked)), esc(fmtDay(r.start)) + ' - ' + esc(fmtDay(r.end)), r.for_wo ? forLink(r.for_wo) : 'company', r.status === 'booked' ? badge('scheduled', 'booked') : r.status === 'active' ? badge('active', 'rented') : badge(r.status)])]); });
    body = `<div class="panel flush">${table(['Order', 'What', 'Qty', 'Supplier', 'Cost', 'Ordered', 'Arrives', 'For', 'Status'], rows.sort((a, b) => b[0] - a[0] || b[1] - a[1]).map((x) => x[2]), { empty: 'No purchases yet.' })}</div>`;
  }
  pc.innerHTML = `<div class="tabs">${[['products', 'Systems & products'], ['tools', 'Tools'], ['vehicles', 'Vehicles'], ['orders', 'Purchase orders']].map(([k, l]) => `<a data-tab="${k}" class="${tab === k ? 'active' : ''}">${l}</a>`).join('')}</div>${body}`;
  $$('[data-tab]', pc).forEach((a) => { a.onclick = () => { PREF.set('shop-tab', a.dataset.tab); render(); }; });
  if ($('#catSel')) $('#catSel').onchange = (e) => { PREF.set('shop-cat', e.target.value); render(); };
  $$('[data-buy]', pc).forEach((b) => { b.onclick = async () => {
    const sup = $('#supSel') ? ' supplier=' + $('#supSel').value : '';
    if (b.dataset.qty) { run(`buy ${b.dataset.buy} 1`); return; }
    if (b.dataset.buy.startsWith('product ')) {
      const mid = b.dataset.buy.split(' ')[1]; const m = S.world.products[mid];
      const v = await supplierForm('Buy ' + (m ? m.name : mid), mid, 1, [{ name: 'qty', label: 'Quantity', type: 'number', value: 1, min: 1 }], 'Order');
      if (v) run(`buy ${b.dataset.buy} ${v.qty}${supArg(v)}`);
      return;
    }
    const v = await form('Buy', [{ name: 'qty', label: 'Quantity', type: 'number', value: 1, min: 1 }], 'Order');
    if (v) run(`buy ${b.dataset.buy} ${v.qty}${sup}`);
  }; });
  $$('[data-rent]', pc).forEach((b) => { b.onclick = () => rentDialog('vehicle:' + b.dataset.rent); });
  $$('[data-rentt]', pc).forEach((b) => { b.onclick = () => rentDialog('tool:' + b.dataset.rentt); });
  wireRentals($('#main'));
});

// ================================================================ STOCK ROOM
route(/^\/stock$/, () => {
  const c = co();
  const rows = c._stock || [];
  const short = rows.filter((r) => r.short > 0);
  const value = rows.reduce((a, r) => a + r.value, 0);
  const pc = page('Stock room', `<button class="btn" id="addStock">＋ Add product</button>${short.length ? `<button class="btn primary" id="orderShort">Order shortfall (${short.length})</button>` : ''}`);
  const status = (r) => (r.status === 'discontinued' ? badge('lost', (S.world.products[r.id] || {})._left > 0 ? `discontinued · last ${S.world.products[r.id]._left} at suppliers` : 'discontinued') : r.short > 0 ? badge('warning', 'order ' + r.short) : r.status === 'eol' ? badge('warning', 'end of life ' + fmtDay(r.eol)) : badge('active', 'ok'));
  const catName = (k) => (ST.categories[k] ? ST.categories[k].name : k);
  const kpi = (v, l, href) => `<div class="kpi" ${href ? `onclick="location.hash='${href}'"` : ''}><div class="v">${v}</div><div class="l">${l}</div></div>`;
  pc.innerHTML = `<div class="grid4" style="margin-bottom:14px">
      ${kpi(rows.filter((r) => r.stock > 0).length, 'Products in stock')}${kpi(money(value), 'Stock value')}${kpi(short.length, 'Below minimum')}${kpi(rows.reduce((a, r) => a + r.on_order, 0), 'Units on order', '#/purchasing')}</div>
    <div class="panel flush"><div class="panel-head" style="padding:12px 14px 0"><h2>Products</h2><div class="actions"><label class="flex small" style="gap:6px;cursor:pointer"><input type="checkbox" id="autoRe" ${c.stock_auto ? 'checked' : ''}> Reorder automatically</label></div></div>
    ${table(['Product', 'System', 'In stock', 'Reserved', 'On order', 'Minimum', 'Price', 'Value', 'Status', ''], rows.map((r) => tr([
      `<b>${esc(r.name)}</b> <span class="muted small">${r.id}</span>`, esc(catName(r.category)),
      { r: `<b>${r.stock}</b>` }, { r: r.reserved || '-' }, { r: r.on_order || '-' },
      { r: `<input class="min-in" type="number" min="0" max="200" value="${r.min || 0}" data-min="${r.id}">` },
      { r: money(r.price) }, { r: money(r.value) }, status(r),
      (r.status === 'discontinued' && !((S.world.products[r.id] || {})._left > 0) ? '' : `<button class="btn sm" data-ord="${r.id}" data-q="${Math.max(1, r.short)}">Order</button> `) + (r.free > 0 ? `<button class="btn sm ${r.status === 'active' ? '' : 'orange'}" data-sellst="${r.id}">Sell</button>` : '')])),
      { empty: 'Your stock room is empty. Use Add product to keep a product in stock, or buy products under Purchasing.' })}</div>
    <p class="small muted">Sell stock you do not need, such as end-of-life systems, to a stock buyer with Sell: you get less than the new price, and much less for discontinued products. Reserved is what open work orders still need and have not ordered yet. When you order materials for a work order, systems are taken from stock first. Set a minimum to keep a product in stock: the shortfall is minimum + reserved - in stock - on order.</p>
    ${(() => { const wr = vals(c.wanted || {}).filter((w) => w.status === 'open'); return wr.length ? `<div class="panel"><h2>Companies looking for discontinued products</h2>${table(['Company', 'Looking for', 'Qty', 'Per unit', 'You have', 'Until', ''], wr.map((w) => { const r = rows.find((x) => x.id === w.product); const free = r ? r.free : 0;
      return tr([`<b>${esc(w.buyer)}</b>`, esc(w.name), { r: w.qty }, { r: money(w.unit) }, { r: free }, esc(fmtDay(w.until)), free > 0 ? `<button class="btn sm primary" data-sellwr="${w.id}" data-max="${Math.min(free, w.qty)}">Sell ${Math.min(free, w.qty)} for ${money(w.unit * Math.min(free, w.qty))}</button>` : '<span class="small muted">none free</span>']); }))}
      <p class="small muted">These products are no longer made, so companies that need them for repairs pay a good price. They are invoiced like a normal customer.</p></div>` : ''; })()}
    <div class="panel"><h2>Tools in the workshop</h2>${table(['Tool', 'You have', 'Price', ''], Object.entries(c.tools).filter(([, n]) => n > 0).map(([k, n]) => tr([esc((ST.tools[k] || {}).name || k), { r: n }, { r: money((ST.tools[k] || {}).price || 0) }, `<button class="btn sm" data-tool="${k}">Order more</button>`])), { empty: 'No tools.' })}</div>`;
  const supOpts = Object.entries(ST.suppliers).filter(([, s]) => s.sells === 'products').map(([k, s]) => [k, s.name]);
  $$('[data-min]', pc).forEach((inp) => { inp.onchange = () => run(`stock min ${inp.dataset.min} ${Math.max(0, parseInt(inp.value, 10) || 0)}`); });
  $('#autoRe').onchange = (e) => run(`stock auto ${e.target.checked ? 'on' : 'off'}`);
  $$('[data-ord]', pc).forEach((b) => { b.onclick = async () => {
    const r = rows.find((x) => x.id === b.dataset.ord);
    const v = await supplierForm('Order ' + r.name, r.id, b.dataset.q, [{ name: 'qty', label: 'Quantity', type: 'number', value: b.dataset.q, min: 1 }]);
    if (v) run(`stock order ${r.id} ${v.qty}${supArg(v)}`);
  }; });
  $$('[data-tool]', pc).forEach((b) => { b.onclick = async () => { const v = await form('Order ' + ST.tools[b.dataset.tool].name, [{ name: 'qty', label: 'Quantity', type: 'number', value: 1, min: 1 }], 'Order'); if (v) run(`buy tool ${b.dataset.tool} ${v.qty}`); }; });
  $$('[data-sellwr]', pc).forEach((b) => { b.onclick = () => run(`sellwanted ${b.dataset.sellwr} ${b.dataset.max}`); });
  $$('[data-sellst]', pc).forEach((b) => { b.onclick = async () => {
    const r = rows.find((x) => x.id === b.dataset.sellst);
    const got = await run(`sellstock ${r.id} ${r.free}`, { show: 'none' }); if (!got) return;
    const o = (co().stock_offers || {})[r.id]; if (!o) return;
    const seek = vals(co().wanted || {}).filter((w) => w.product === r.id && w.status === 'open');
    const v = await form('Sell ' + r.name + ' from stock', [{ name: 'qty', label: `Quantity (max ${r.free})`, type: 'number', value: r.free, min: 1, max: r.free }], 'Sell',
      `${seek.map((w) => `<b>${esc(w.buyer)}</b> is looking for ${w.qty} and pays <b>${money(w.unit)}</b> each: use the list below the products.<br>`).join('')}<b>${esc(o.buyer)}</b> offers <b>${money(o.unit)}</b> per unit (new ${money(o.base)}${o.status === 'eol' ? ', less because it is end of life' : o.status === 'discontinued' ? ', much less because it is discontinued' : ''}). The offer is valid today.${r.reserved ? `<br>${r.reserved} unit(s) are reserved for work orders and are not sold.` : ''}`);
    if (v) run(`sellstock ${r.id} ${Math.min(r.free, Math.max(1, +v.qty))} accept`);
  }; });
  if ($('#orderShort')) $('#orderShort').onclick = async () => { const v = await form('Order everything below minimum', [{ name: 'sup', label: 'Supplier', type: 'select', options: [['', 'Automatic: standard wholesaler, or the fastest'], ...supOpts] }], 'Order', short.map((r) => `${esc(r.name)} x${r.short}`).join('<br>')); if (v) run(`stock order${supArg(v)}`); };
  $('#addStock').onclick = async () => {
    const list = sortBy(vals(S.world.products).filter((m) => m.status !== 'discontinued'), (m) => m.category + m.name);
    const v = await form('Keep a product in stock', [{ name: 'id', label: 'Product', type: 'select', wide: true, options: list.map((m) => [m.id, `${catName(m.category)} - ${m.name} (${money(m._price)})`]) },
      { name: 'min', label: 'Minimum in stock', type: 'number', value: 2, min: 0 }, { name: 'sup', label: 'Supplier', type: 'select', options: [['', 'Automatic: standard wholesaler, or the fastest'], ...supOpts] }], 'Save & order', 'Check who has it on the shelf with the Order button afterwards, or type: supply &lt;product&gt;.');
    if (v) run([`stock min ${v.id} ${v.min}`, `stock order ${v.id}${supArg(v)}`]);
  };
});

// ================================================================ STAFF
route(/^\/staff$/, () => {
  const c = co();
  const pc = page('Staff', `<button class="btn" data-run="vacancy">📣 Post a vacancy</button><button class="btn" id="msgAll">✉ Message all</button>`);
  const list = sortBy(vals(c.employees), (e) => e.role + e.name);
  pc.innerHTML = `<div class="panel flush">${table(['ID', 'Name', 'Role', 'Skill', 'Certificates', 'Wage', 'Morale', 'Output', 'Status', 'Working on'], list.map((e) => {
      const perf = e.perf || []; const exp = perf.reduce((a, p) => a + p[1], 0), got = perf.reduce((a, p) => a + p[2], 0);
      const out = exp ? Math.round((100 * got) / exp) : null;
      const st = e.temp ? badge(e.status === 'active' ? 'scheduled' : 'pending', (e.status === 'active' ? 'temp until ' : 'temp from ' + fmtDay(e.temp.start) + ' to ') + fmtDay(e.temp.until)) : e.leaving != null ? badge('warning', 'leaves ' + fmtDay(e.leaving)) : e.training ? badge('scheduled', 'training until ' + fmtDay(e.training.end)) : badge(e.status === 'active' ? 'active' : 'pending', e.status);
      return tr([e.id, `<b>${esc(e.name)}</b>${e.temp ? ' <span class="chip">agency</span>' : ''}`, esc(e.role) + (e.role === 'apprentice' && c.employees[e.mentor] ? `<br><span class="small muted">with ${esc(c.employees[e.mentor].name)}</span>` : ''), stars(e.skill), e.certs.map((x) => `<span class="chip">${esc((ST.courses[x] || {}).name || x)}</span>`).join('') || '<span class="muted">-</span>', { r: e.temp ? money(e.temp.rate) + '/h' : money(e.wage) }, meter(e.morale),
        out == null ? '-' : `<span class="${out < 80 ? 't-red' : 't-green'}">${out}%</span>`, st, esc((e._busy || []).join(', ') || '-')]);
    }))}</div>
    <div class="panel"><div class="panel-head"><h2>Job market</h2><div class="actions"><span class="small muted">New candidates appear every Monday; a vacancy brings more.</span></div></div>
    ${table(['', 'Name', 'Role', 'Skill', 'Certificates', 'Asks', ''], vals(c.candidates).map((e) => tr([e.id, `<b>${esc(e.name)}</b>`, esc(e.role), stars(e.skill), e.certs.map((x) => `<span class="chip">${esc((ST.courses[x] || {}).name || x)}</span>`).join('') || '-', { r: money(e.wage) }, `<button class="btn sm primary" data-hire="${e.id}">Hire…</button>`])), { empty: 'No candidates right now.' })}</div>
    <div class="panel"><div class="panel-head"><h2>Temporary staff - ${esc(c._agency || 'agency')}</h2><div class="actions"><span class="small muted">Start the next working day, leave by themselves. Billed every Friday; no notice, no payroll tax.</span></div></div>
    ${table(['', 'Name', 'Role', 'Skill', 'Certificates', 'Rate', 'Per day', ''], (c._temp_pool || []).map((e) => tr([e.id, `<b>${esc(e.name)}</b>`, esc(e.role), stars(e.skill), e.certs.map((x) => `<span class="chip">${esc((ST.courses[x] || {}).name || x)}</span>`).join('') || '-', { r: money(e.rate) + '/h' }, { r: money(e.rate * 8) }, `<button class="btn sm primary" data-temp="${e.id}">Book…</button>`])), { empty: 'Nobody available this week; new people on Monday.' })}</div>`;
  $$('[data-temp]', pc).forEach((b) => { b.onclick = async () => { const e = (c._temp_pool || []).find((x) => x.id === b.dataset.temp);
    const v = await form('Book ' + e.name + ' (' + e.role + ')', [{ name: 'd', label: 'Working days (1-60)', type: 'number', value: 5, min: 1, max: 60 }], 'Book', `${money(e.rate)} per hour, ${money(e.rate * 8)} per working day + VAT. They start on the next working day and you plan them like your own staff.`);
    if (v) run(`hiretemp ${e.id} ${v.d}`); }; });
  $$('tbody tr', pc).forEach((row, i) => { if (i < list.length) { row.classList.add('click'); row.onclick = () => staffDialog(list[i].id); } });
  $$('[data-hire]', pc).forEach((b) => { b.onclick = async () => { const e = c.candidates[b.dataset.hire]; const v = await form('Hire ' + e.name, [{ name: 'w', label: 'Monthly wage offer', type: 'number', value: e.wage }], 'Make offer', 'Offer less and they may refuse; new staff start after their notice period.'); if (v) run(`hire ${e.id} ${v.w}`); }; });
  $('#msgAll').onclick = async () => { const v = await form('Message to all staff', [{ name: 't', label: 'Message', type: 'textarea', value: 'Good work everyone!', wide: true }], 'Send'); if (v) run('msg staff ' + v.t); };
});
function staffDialog(eid) {
  const c = co(); const e = c.employees[eid];
  const courses = Object.entries(ST.courses).filter(([k, x]) => !e.certs.includes(k) && x.requires.every((r) => e.certs.includes(r)));
  const m = modal({ title: e.name, wide: true, body: `<div class="grid2"><div class="kv"><div>Role</div><div>${esc(e.role)}</div><div>Skill</div><div>${stars(e.skill)} (${e.xp || 0} xp)</div><div>Wage</div><div>${money(e.wage)} / month</div><div>Morale</div><div>${meter(e.morale)}</div>
      ${e.role === 'apprentice' ? `<div>Works with</div><div><select id="pairSel" style="max-width:220px"><option value="none">(nobody in particular)</option>${vals(c.employees).filter((t) => t.role === 'technician').map((t) => `<option value="${t.id}" ${t.id === e.mentor ? 'selected' : ''}>${esc(t.name)} ${stars(t.skill).replace(/<[^>]+>/g, '')}</option>`).join('')}</select></div>` : ''}
      ${e.role === 'technician' && vals(c.employees).some((a) => a.mentor === eid) ? `<div>Apprentice</div><div>${vals(c.employees).filter((a) => a.mentor === eid).map((a) => esc(a.name)).join(', ')}</div>` : ''}
      <div>Warnings</div><div>${e.warnings || 0}</div><div>E-mail</div><div>${esc(e.email || '-')}</div><div>Phone</div><div>${esc(e.phone)}</div><div>Last talk</div><div>${e.last_contact != null ? esc(fmtDay(e.last_contact)) : '-'}</div></div>
      <div><div class="section-title" style="margin-top:0">Talk</div><div class="flex wrap"><button class="btn" data-a="talk ${eid} motivate">Motivate</button><button class="btn" data-a="talk ${eid} praise">Praise</button><button class="btn" data-a="talk ${eid} warn">Official warning</button><button class="btn" data-a="review ${eid}" data-m="1">Review output</button><button class="btn" data-a="call ${eid}" data-m="1">☎ Call</button></div>
      <div class="section-title">Training</div><div class="flex"><select id="crs">${courses.map(([k, x]) => `<option value="${k}">${esc(x.name)} - ${money(x.cost)}, ${x.days} days</option>`).join('') || '<option value="">No courses available</option>'}</select><button class="btn" id="trainBtn">Book</button></div>
      <div class="section-title">Contract</div><div class="flex wrap"><input id="newWage" type="number" value="${e.wage}" style="width:120px"><button class="btn" id="wageBtn">Change wage</button>${e.role === 'apprentice' ? `<button class="btn" data-a="promote ${eid}">Promote</button>` : ''}
      ${e.temp ? '' : e.leaving != null ? `<button class="btn" data-a="fire ${eid} cancel">Cancel dismissal</button>` : `<button class="btn danger" data-a="fire ${eid}" data-c="Dismiss ${esc(e.name)} with one month notice?">Dismiss</button>`}</div>
      ${e.temp ? `<div class="section-title">Agency booking</div><div class="small">${esc(e.temp.agency)}: ${money(e.temp.rate)}/hour, ${esc(fmtDay(e.temp.start))} - ${esc(fmtDay(e.temp.until))}, ${e.temp.days_worked || 0} day(s) worked.</div><div class="flex wrap" style="margin-top:6px"><button class="btn" data-a="extendtemp ${eid} 5">Extend 5 days</button><button class="btn" data-a="extendtemp ${eid} 20">Extend 20 days</button><button class="btn danger" data-a="endtemp ${eid}" data-c="End the booking of ${esc(e.name)} after today?">End booking</button></div>` : ''}</div></div>`, buttons: [{ label: 'Close' }] });
  if (e.temp) { $$('#trainBtn, #crs, #wageBtn, #newWage', m.el).forEach((x) => { x.disabled = true; x.title = 'Temps are trained and paid by their agency'; }); }
  $$('[data-a]', m.el).forEach((b) => { b.onclick = async () => { if (b.dataset.c && !(await confirmBox(b.dataset.c, e.temp ? 'End booking' : 'Dismiss', 'danger'))) return; m.close(); run(b.dataset.a, { show: b.dataset.m ? 'modal' : 'toast' }); }; });
  $('#trainBtn', m.el).onclick = () => { const v = $('#crs', m.el).value; if (v) { m.close(); run(`train ${eid} ${v}`); } };
  if ($('#pairSel', m.el)) $('#pairSel', m.el).onchange = (ev) => { m.close(); run(`pair ${eid} ${ev.target.value}`); };
  $('#wageBtn', m.el).onclick = () => { m.close(); run(`wage ${eid} ${$('#newWage', m.el).value}`); };
}

// ================================================================ TECHNICAL FIELDS
route(/^\/fields$/, () => {
  const c = co();
  const pc = page('Technical fields');
  const kids = (f) => Object.keys(ST.fields).filter((k) => ST.fields[k].requires[0] === f);
  const node = (f, depth) => {
    const x = ST.fields[f]; const own = c.fields.includes(f); const can = c._unlockable.includes(f);
    const pending = c.licenses && c.licenses[f] != null && !own;
    return `<div class="tnode ${own ? 'owned' : can ? 'can' : 'locked'} ${depth ? 'child' : ''}" style="margin-left:${depth * 22}px"><div class="flex"><b class="grow">${esc(x.name)}</b>${own ? badge('active', 'licensed') : pending ? badge('pending', 'granted ' + fmtDay(c.licenses[f])) : can ? `<button class="btn sm orange" data-run="unlock ${f}" data-confirm="Apply for the ${esc(x.name)} license (${money(x.license)})?">Unlock ${money(x.license)}</button>` : badge('draft', 'locked')}</div>
      <div class="small muted">Needs certificate: ${esc((ST.courses[x.cert] || {}).name || x.cert)}${x.requires.length ? ' · after ' + x.requires.map(fieldName).join(', ') : ''}</div>
      <div class="small">${Object.values(ST.jobs).filter((j) => j.field === f && !j.maint).map((j) => `<span class="chip">${esc(j.name)}</span>`).join('')}</div></div>` + kids(f).map((k) => node(k, depth + 1)).join('');
  };
  pc.innerHTML = `<p class="muted small" style="margin-top:-6px">Each branch needs a license and at least one employee with the right certificate (book courses on the Staff page).</p><div class="tree">${ST.root_fields.map((f) => `<div class="branch">${node(f, 0)}</div>`).join('')}</div>`;
});

// ================================================================ VEHICLES & TOOLS
route(/^\/assets$/, () => {
  const c = co();
  const pc = page('Vehicles & tools', `<button class="btn" data-rentnew>🗓 Rent between dates</button><a class="btn" href="#/purchasing">🛒 Buy more</a>`);
  pc.innerHTML = `<div class="panel"><h2>Vehicles</h2>${table(['ID', 'Type', 'Seats', 'Cargo', 'Electric', 'Per month', 'Status', ''], vals(c.vehicles).map((v) => { const t = ST.vehicles[v.type]; return tr([v.id, `<b>${esc(t.name)}</b>`, t.seats, t.cargo, t.electric ? 'yes' : 'no', { r: money(t.monthly) }, (v.rental_until != null ? (v.status === 'reserved' ? badge('scheduled', 'booked from ' + fmtDay(v.rental_from)) : badge('warning', 'rented until ' + fmtDay(v.rental_until - 1))) : badge('active', 'owned')) + (v.for_wo ? ' for ' + forLink(v.for_wo) : ''), v.rental_until == null ? `<button class="btn sm danger" data-run="sell vehicle ${v.id}" data-confirm="Sell ${esc(t.name)} ${v.id}?">Sell</button>` : '']); }), { empty: 'No vehicles.' })}</div>
    <div class="grid2"><div class="panel"><h2>Tools</h2>${table(['Tool', 'Count', ''], Object.entries(c.tools).filter(([, n]) => n > 0).map(([k, n]) => tr([esc((ST.tools[k] || {}).name || k), n, `<button class="btn sm" data-run="sell tool ${k}" data-confirm="Sell one ${esc((ST.tools[k] || {}).name || k)}?">Sell one</button>`])))}</div>
    <div class="panel"><div class="panel-head"><h2>Stock</h2><div class="actions"><a href="#/stock">Stock room →</a></div></div>${table(['Product', 'Count'], Object.entries(c.inventory).filter(([, n]) => n > 0).map(([k, n]) => tr([esc(prod(k) ? prod(k).name : k), { r: n }])), { empty: 'Nothing in stock.' })}</div></div>${rentalsPanel(c)}`;
  wireRentals($('#main'));
});

// ================================================================ CONTRACTS & SUPPLIERS
route(/^\/contracts$/, () => {
  const c = co();
  const pc = page('Contracts & suppliers', `<button class="btn primary" id="newMc">＋ Maintenance contract</button>`);
  const mcs = sortBy(vals(c.contracts), (m) => -idNum(m.id));
  pc.innerHTML = `<div class="panel"><h2>Maintenance contracts</h2><p class="small muted">A contract customer with overdue invoices can be refused maintenance until they pay; the visits start again by themselves once everything is paid.</p>${table(['Contract', 'Customer', 'Field', 'Fee', 'Visits / year', 'Next visit', 'Status', ''], mcs.map((m) => tr([m.id, esc(cust(m.customer).name), esc(fieldName(m.field)), { r: money(m.fee) + '/mo' }, m.visits, m.next_visit != null ? esc(fmtDay(m.next_visit)) : '-',
      badge(m.status, m.status === 'countered' ? 'counter ' + money(m.counter) : m.status === 'terminating' ? 'ends ' + fmtDay(m.end) : null) + (m.hold ? ` <span class="badge missed" title="${esc('No maintenance until ' + m.hold.invoices.join(', ') + ' is paid')}">on hold: unpaid</span>` : (m._debts || []).length && ['active', 'terminating'].includes(m.status) ? ` <span class="badge warning" title="${esc('Overdue: ' + m._debts.join(', '))}">owes you</span>` : ''),
      (m.hold ? `<button class="btn sm" data-run="contract resume ${m.id}">Resume visits</button> ` : (m._debts || []).length && ['active', 'terminating'].includes(m.status) ? `<button class="btn sm danger" data-run="contract refuse ${m.id}" data-confirm="${esc(`Refuse maintenance under ${m.id} until ${cust(m.customer).name} pays ${m._debts.join(', ')}? A planned visit is cancelled; visits resume by themselves once they pay.`)}">Refuse maintenance</button> ` : '') + (m.status === 'countered' ? `<button class="btn sm ok" data-run="contract accept ${m.id}">Accept</button> <button class="btn sm" data-run="contract withdraw ${m.id}">Withdraw</button>` : m.status === 'active' ? `<button class="btn sm danger" data-run="contract end ${m.id}" data-confirm="End contract ${m.id}? It stops after one month notice.">End</button>` : m.status === 'offered' ? `<button class="btn sm" data-run="contract withdraw ${m.id}">Withdraw</button>` : '')])), { empty: 'No maintenance contracts. Happy customers are the best candidates.' })}</div>
    <div class="panel"><h2>Suppliers</h2><p class="small muted">Ask for a discount contract: a lower price in exchange for a minimum monthly purchase.</p>${table(['Supplier', 'Sells', 'Contract', ''], Object.entries(ST.suppliers).map(([k, s]) => { const sc = vals(c.supplier_contracts).filter((x) => x.supplier === k).pop();
      return tr([`<b>${esc(s.name)}</b>${s.fields ? `<br><span class="small muted">specialist: ${esc(s.fields.map((f) => ST.fields[f].name).join(', '))}</span>` : ''}`, esc(s.sells) + (s.stock_days ? `<br><span class="small muted">${s.stock_days} day${s.stock_days > 1 ? 's' : ''} from stock, ${s.lead < 1 ? 'fast' : s.lead > 1 ? 'slow' : 'normal'} from the factory</span>` : ''), sc ? badge(sc.status, sc.status === 'active' ? `${sc.discount}% off, min ${money(sc.min_spend)}/mo` : sc.status === 'countered' ? `counter ${sc.counter}%` : null) : '-',
        sc && sc.status === 'countered' ? `<button class="btn sm ok" data-run="supplier accept ${sc.id}">Accept</button>`
          : sc && sc.status === 'active' ? (sc.reneg && sc.reneg.status === 'countered' ? `<span class="small">They offer <b>${sc.reneg.counter}%</b> instead of ${sc.reneg.discount}%</span> <button class="btn sm ok" data-run="supplier accept ${sc.id}">Accept ${sc.reneg.counter}%</button> <button class="btn sm" data-run="supplier decline ${sc.id}">Keep ${sc.discount}%</button>`
            : sc.reneg ? `<span class="small muted">asked for ${sc.reneg.discount}%, answer by ${esc(fmtDay(sc.reneg.respond))}</span>`
            : `<button class="btn sm primary" data-reneg="${sc.id}">Renegotiate</button>`) + ` <button class="btn sm danger" data-run="supplier end ${sc.id}" data-confirm="End the contract with ${esc(s.name)}?">End</button>` : `<button class="btn sm" data-sup="${k}">Ask for discount</button>`]); }))}</div>`;
  $('#newMc').onclick = () => maintenanceDialog(Object.keys(c.customers)[0]);
  $$('[data-reneg]', pc).forEach((b) => { b.onclick = async () => {
    const sc = c.supplier_contracts[b.dataset.reneg]; const s = ST.suppliers[sc.supplier];
    const v = await form('Renegotiate the discount with ' + s.name, [{ name: 'd', label: 'New discount (%)', type: 'number', value: sc.discount + 1, step: '0.5', min: 0.5 }], 'Ask',
      `You now get <b>${sc.discount}%</b> with a minimum purchase of <b>${money(sc.min_spend)}</b> per month. A higher discount comes with a higher minimum; the more you bought from them lately, the more they give. Asking for less always works and lowers the minimum. Your current discount stays until they answer.`);
    if (v) run(`supplier renegotiate ${sc.id} ${v.d}`);
  }; });
  $$('[data-sup]', pc).forEach((b) => { b.onclick = async () => { const v = await form('Discount contract', [{ name: 'd', label: 'Discount (%)', type: 'number', value: 5, step: '0.5' }], 'Ask'); if (v) run(`supplier contract ${b.dataset.sup} ${v.d}`); }; });
});

// ================================================================ FINANCE
route(/^\/finance$/, () => {
  const c = co();
  const rec = vals(c.invoices).filter((i) => i.status === 'sent' || i.status === 'collector' || (['partly paid', 'written off'].includes(i.status) && !(i._court || []).length));
  const cases = sortBy(vals(c.invoices).filter((i) => i.court), (i) => -idNum(i.id));
  const owed = (i) => (i.court ? i.court.total - i.court.paid : i._owed != null ? i._owed : i.amount);
  const courtBtn = (i) => { const why = i._court || ['not possible']; return `<button class="btn sm ${why.length ? '' : 'danger'}" ${why.length ? `disabled title="${esc('Court: ' + why.join('; '))}"` : ''} data-run="court ${i.id}" data-confirm="Take ${i.id} (${money(owed(i))}) to court? You pay the court fee now (${money(owed(i) <= 2500 ? 125 : owed(i) <= 12500 ? 300 : 600)}); the customer has to pay it back with the claim and interest.">Court</button>`; };
  const bills = vals(c.bills).filter((b) => b.status === 'unpaid');
  const mc = c._monthly;
  const pc = page('Finance', `${Object.keys(c.deposits).length ? `<button class="btn primary" data-run="process all">Process ${Object.keys(c.deposits).length} payment(s)</button>` : ''}${bills.length ? `<button class="btn" data-run="pay all">Pay all bills</button>` : ''}`);
  pc.innerHTML = `<div class="grid4" style="margin-bottom:14px"><div class="kpi ${c.cash < 0 ? 'bad' : ''}"><div class="v">${money(c.cash)}</div><div class="l">Cash</div></div>
      <div class="kpi"><div class="v">${money(rec.reduce((a, i) => a + owed(i), 0) + cases.filter((i) => i.court.status !== 'done').reduce((a, i) => a + owed(i), 0))}</div><div class="l">To receive (${rec.length + cases.filter((i) => i.court.status !== 'done').length})</div></div>
      <div class="kpi ${c._credit_hold ? 'bad' : ''}"><div class="v">${money(bills.reduce((a, b) => a + b.amount, 0))}</div><div class="l">Bills to pay (${bills.length})</div>${c._credit_hold ? '<div class="s t-red">Credit hold: suppliers stop delivering</div>' : ''}</div>
      <div class="kpi"><div class="v">${money(Object.values(mc).reduce((a, b) => a + b, 0))}</div><div class="l">Monthly costs</div><div class="s">wages ${money(mc.wages)} · vehicles ${money(mc.vehicles)} · rent ${money(mc.rent)} · interest ${money(mc.interest)}</div></div></div>
    ${Object.keys(c.deposits).length ? `<div class="panel"><h2>Received payments to process</h2>${table(['Payment', 'Invoice', 'Amount', 'Received'], vals(c.deposits).map((d) => tr([d.id, d.invoice, { r: money(d.amount) }, esc(fmtDay(d.day))])))}</div>` : ''}
    <div class="grid2"><div class="panel"><h2>Open invoices</h2>${table(['Invoice', 'Customer', 'Amount', 'Due', 'Reminders', ''], sortBy(rec, (i) => i.due).map((i) => tr([i.id, esc(cust(i.customer).name) + (cust(i.customer).bad_payer ? ' <span class="badge missed" title="Has been with the debt collector before">bad payer</span>' : ''), { r: money(i.amount) },
      S.day > i.due ? `<b class="t-red">${esc(fmtDay(i.due))}</b><br><span class="small t-red">${S.day - i.due} days overdue</span>` : esc(fmtDay(i.due)),
      { r: i.reminders ? `${i.reminders}${i._ignored ? `<br><span class="small t-red">${i._ignored} ignored</span>` : ''}` : '0' },
      i.status === 'collector' ? `<span class="badge warning" title="Expected news around ${esc(fmtDay(i.collector.outcome_day))}">with debt collector</span>`
        : i.status !== 'sent' ? `${badge('warning', i.status)} ${courtBtn(i)}`
        : (i.promise != null && i.promise >= S.day ? `<span class="small t-yellow">promised ${esc(fmtDay(i.promise))}</span><br>` : '') + (S.day > i.due + 25 ? courtBtn(i) + ' ' : '') + callBtn(i) + (S.day >= i.due - 2 ? `<button class="btn sm" data-run="remind ${i.id}">Remind</button> ` : '') + (S.day > i.due ? `<button class="btn sm ${(i._collect || []).length ? '' : 'danger'}" ${(i._collect || []).length ? `disabled title="${esc('Not yet: ' + i._collect.join('; '))}"` : ''} data-run="collect ${i.id}" data-confirm="Hand ${i.id} (${money(i.amount)}) to the debt collector? File fee €45, they keep 10% of what they recover. The customer will not be happy.">Debt collector</button>` : '')])), { empty: 'No open invoices.' })}
      <p class="small muted">You can send the debt collector when an invoice is more than 7 days overdue and the customer ignored 3 reminders (they get 2 days to react to each one). More than 25 days overdue, or when the debt collector could not recover it all, you can take it to court: the judge orders the customer to pay, and you agree how much they pay per week.</p></div>
    <div class="panel"><h2>Bills</h2>${table(['Bill', 'From', 'For', 'Amount', 'Due', ''], sortBy(bills, (b) => b.due).map((b) => tr([b.id, esc(b.supplier), esc(b.po || ''), { r: money(b.amount) }, S.day > b.due ? `<b class="t-red">${esc(fmtDay(b.due))}</b>` : esc(fmtDay(b.due)), `<button class="btn sm" data-run="pay ${b.id}">Pay</button>`])), { empty: 'No unpaid bills.' })}</div></div>
    ${cases.length ? `<div class="panel"><h2>Court cases</h2>${table(['Invoice', 'Customer', 'Owed', 'Paid', 'Per week', 'Next', 'Status', ''], cases.map((i) => { const k = i.court;
      const st = { filed: badge('scheduled', 'hearing ' + fmtDay(k.hearing)), judgment: badge('warning', 'judgment: agree payments'), plan: badge('active', 'payment plan'),
        default: badge('cancelled', 'stopped paying'), seizure: badge('warning', 'goods seized'), done: badge(i.status === 'paid' ? 'paid' : 'warning', i.status === 'paid' ? 'paid off' : i.status) }[k.status] || badge(k.status);
      return tr([i.id, esc(cust(i.customer).name), { r: money(k.total) }, { r: money(k.paid) }, { r: k.weekly ? money(k.weekly) : k.status === 'judgment' ? `<span class="muted">offer ${money(k.offer)}</span>` : '-' },
        k.status === 'plan' ? esc(fmtDay(k.next_pay)) + (k.missed ? ' <span class="t-red small">missed ' + k.missed + '</span>' : '') : '-', st,
        k.status === 'judgment' ? `<button class="btn sm primary" data-court="${i.id}">Discuss payments</button>`
          : k.status === 'seizure' ? `<button class="btn sm primary" data-seized="${i.id}">Sell goods</button>`
          : k.status === 'default' || (k.status === 'plan' && k.missed) ? `<button class="btn sm ${k.status === 'default' ? 'primary' : ''}" data-seize="${i.id}">Seize goods</button>${k.status === 'default' ? ` <button class="btn sm" data-run="court ${i.id} bailiff" data-confirm="Let the bailiff collect the rest? They keep 15%, and sometimes find nothing.">Bailiff</button>` : ''}` : '']); }))}
      ${cases.some((i) => ['default', 'seizure'].includes(i.court.status) || (i.court.status === 'plan' && i.court.missed)) ? '<p class="small muted">A customer who does not keep to the court payment plan can have their goods seized: vehicles, stock, a coffee machine, cash, valuables, a TV or stereo. You see the average price of each item and pick what to sell; a sale brings between 10% below and 10% above that price. Whatever comes in above the debt goes back to the customer.</p>' : ''}</div>` : ''}
    <div class="panel"><h2>Transactions</h2>${table(['Date', 'Amount', 'Description'], c.ledger.slice().reverse().slice(0, 60).map((l) => tr([esc(fmtDay(l.day)), { r: `<span class="${l.amount < 0 ? 't-red' : 't-green'}">${money2(l.amount)}</span>` }, esc(l.text)])))}</div>`;
});

/* Agree with the customer how much they pay per week after the judgment. */
function courtDialog(id, note = '') {
  const i = co().invoices[id]; const k = i && i.court;
  if (!k || k.status !== 'judgment') { if (note) toast(note, 'ok'); return; }
  const cu = cust(i.customer);
  const weeks = (x) => Math.ceil((k.total - k.paid) / x);
  modal({ title: `Payment plan ${id} - ${cu.name}`,
    body: `${note ? `<div class="update-note">${esc(note)}</div>` : ''}<p>The judge ruled that <b>${esc(cu.name)}</b> has to pay <b>${money(k.total)}</b> (claim ${money(k.claim)} + court fee ${money(k.fee)} + interest ${money(k.interest)}).</p>
      <p>They offer <b>${money(k.offer)} per week</b> (about ${weeks(k.offer)} weeks). Ask for more, accept, or let the judge decide${k.rounds ? '' : ' after you tried to agree'}. Round ${k.rounds} of 3.</p>
      <label class="f"><span>You ask per week (€)</span><input type="number" id="ctAsk" min="1" step="5" value="${Math.round(k.offer * 1.5 / 5) * 5}"></label><div class="small muted" id="ctWeeks"></div>`,
    onOpen: (bg) => { const upd = () => { const v = +$('#ctAsk', bg).value; $('#ctWeeks', bg).textContent = v > 0 ? `That is paid off in about ${weeks(v)} weeks.` : ''; }; $('#ctAsk', bg).oninput = upd; upd(); },
    buttons: [
      ...(k.rounds ? [{ label: 'Let the judge decide (€50)', onClick: async (close) => { close(); await run(`court ${id} judge`); } }] : []),
      { label: `Accept ${money(k.offer)}/week`, cls: 'ok', onClick: async (close) => { close(); await run(`court ${id} accept`); } },
      { label: 'Ask', cls: 'primary', onClick: async (close, bg) => { const v = +$('#ctAsk', bg).value; if (!(v > 0)) return; close(); const r = await run(`court ${id} ask ${v}`, { show: 'none' }); if (r) courtDialog(id, plain(r.out)); } }] });
}
document.addEventListener('click', (e) => { const b = e.target.closest('[data-court]'); if (b) courtDialog(b.dataset.court); });
document.addEventListener('click', (e) => { const b = e.target.closest('[data-seized]'); if (b) seizureDialog(b.dataset.seized); });
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-seize]'); if (!b) return;
  const id = b.dataset.seize; const i = co().invoices[id];
  if (!(await confirmBox(`Have the bailiff seize goods of ${cust(i.customer).name}? The visit costs €95. You then pick what to sell; each item brings 10% below to 10% above its average price.`, 'Seize goods', 'danger'))) return;
  const r = await run(`court ${id} seize`, { show: 'none' });
  if (r) seizureDialog(id);
});

/* Seized goods of a customer who stopped paying: pick what to sell. */
const GOOD_ICON = { vehicle: '🚐', stock: '📦', coffee: '☕', cash: '💶', valuables: '💍', tv: '📺', stereo: '🔊' };
const GOOD_KIND = { vehicle: 'Vehicle', stock: 'Stock', coffee: 'Coffee machine', cash: 'Cash', valuables: 'Valuables', tv: 'TV', stereo: 'Stereo' };
function seizureDialog(id, note = '') {
  const i = co().invoices[id]; const k = i && i.court;
  if (!k || k.status !== 'seizure') { if (note) toast(note, 'ok'); return; }
  const cu = cust(i.customer);
  const owed = k.total - k.paid;
  const left = k.goods.filter((x) => x.sold == null);
  const avgLeft = left.reduce((a, x) => a + x.avg, 0);
  const rows = k.goods.map((x) => tr([`${GOOD_ICON[x.kind] || ''} <b>${esc(x.name)}</b>`, esc(GOOD_KIND[x.kind] || x.kind),
    { r: money(x.avg) }, { r: x.kind === 'cash' ? '<span class="muted small">the exact amount</span>' : `<span class="muted small">${money(x.avg * 0.9)} - ${money(x.avg * 1.1)}</span>` },
    x.sold != null ? `<span class="t-green">${x.kind === 'cash' ? 'collected' : 'sold for'} ${money(x.sold)}</span>` : `<button class="btn sm primary" data-sell="${x.n}">${x.kind === 'cash' ? 'Collect' : 'Sell'}</button>`]));
  const m = modal({ title: `Seized goods - ${cu.name} (${id})`, wide: true,
    body: `${note ? `<div class="update-note">${esc(note).replace(/\n/g, '<br>')}</div>` : ''}
      <p>Still owed: <b>${money(owed)}</b> of ${money(k.total)}. The unsold goods are worth about <b>${money(avgLeft)}</b> on average. A sale brings 10% below to 10% above the average price; anything above the debt goes back to the customer.</p>
      ${table(['Item', 'Kind', 'Average price', 'You get', ''], rows)}`,
    buttons: [{ label: 'Stop, give the rest back', onClick: async (close) => { close(); await run(`court ${id} stop`); } },
      ...(left.length > 1 ? [{ label: 'Sell everything', cls: 'primary', onClick: async (close) => { close(); const r = await run(`court ${id} sell all`, { show: 'none' }); if (r) seizureDialog(id, plain(r.out)); } }] : [])] });
  $$('[data-sell]', m.el).forEach((b) => { b.onclick = async () => { m.close(); const r = await run(`court ${id} sell ${b.dataset.sell}`, { show: 'none' }); if (r) seizureDialog(id, plain(r.out)); }; });
}

// ================================================================ BANK
route(/^\/bank$/, () => {
  const c = co(); const b = c.bank;
  const hist = S.world.rate_history.slice(-30);
  const pc = page('Bank & loans', `<button class="btn" id="talkBtn">☎ Talk to the bank</button>`);
  const pts = hist.concat([[S.day, S.world.base_rate]]);
  const minD = pts[0][0], maxD = Math.max(S.day, minD + 1), maxR = Math.max(4, ...pts.map((p) => p[1])) + 0.5;
  const X = (d) => 40 + ((d - minD) / (maxD - minD)) * 540, Y = (r) => 140 - (r / maxR) * 120;
  let path = ''; pts.forEach((p, i) => { path += (i ? ` H${X(p[0]).toFixed(1)} V${Y(p[1]).toFixed(1)}` : `M${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`); });
  const chart = `<svg class="rate-chart" viewBox="0 0 600 160">${[0, 2, 4, 6, 8].filter((r) => r <= maxR).map((r) => `<line x1="40" x2="580" y1="${Y(r)}" y2="${Y(r)}" stroke="var(--line)"/><text x="34" y="${Y(r) + 4}" font-size="10" text-anchor="end" fill="var(--muted)">${r}%</text>`).join('')}
    <path d="${path}" fill="none" stroke="var(--accent)" stroke-width="2.5"/>${hist.map((p) => `<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="3" fill="var(--accent-2)"><title>${fmtDay(p[0], true)}: ${p[1].toFixed(2)}%</title></circle>`).join('')}
    <text x="40" y="156" font-size="10" fill="var(--muted)">${fmtDay(minD, true)}</text><text x="580" y="156" font-size="10" text-anchor="end" fill="var(--muted)">today</text></svg>`;
  const loans = vals(b.loans).filter((l) => l.status === 'active');
  pc.innerHTML = `${b.hearing != null ? `<div class="hold-banner"><b>Bankruptcy hearing on ${esc(fmtDay(b.hearing, true))}.</b> Bring your balance above -${money(b.overdraft)} before then, or ask the bank to postpone (${b.postponed}/2 used).
      <div class="flex" style="margin-top:8px"><button class="btn" data-run="bank talk postpone">Ask to postpone</button><button class="btn" data-run="bank talk restructure">Ask for a restructuring</button></div></div>` :
      b.warning != null ? `<div class="hold-banner"><b>Warning:</b> you are over your overdraft limit since ${esc(fmtDay(b.warning))}. The bank files for bankruptcy if this lasts 20 days.</div>` : ''}
    <div class="grid4" style="margin-bottom:14px"><div class="kpi"><div class="v">${S.world.base_rate.toFixed(2)}%</div><div class="l">Central bank rate</div><div class="s">reviewed every six weeks</div></div>
      <div class="kpi ${'DE'.includes(b.rating) ? 'bad' : b.rating === 'A' ? 'good' : ''}"><div class="v">${esc(b.rating)}</div><div class="l">Your credit rating</div><div class="s">reputation, debt, payments, taxes</div></div>
      <div class="kpi"><div class="v">${money(b.debt)}</div><div class="l">Total loans</div><div class="s">${loans.length} loan(s) · missed payments ${b.missed}</div></div>
      <div class="kpi"><div class="v">${money(b.overdraft)}</div><div class="l">Overdraft limit</div><div class="s">interest ${(S.world.base_rate + 8).toFixed(2)}% per year</div></div></div>
    <div class="grid2"><div class="panel"><h2>Interest rate history</h2>${chart}<p class="small muted">Loans taken at different moments carry different rates. A variable loan follows this line; a fixed loan keeps its rate for the whole term.</p></div>
    <div class="panel"><h2>Borrow today ${b.limit ? `<span class="small muted" style="font-weight:400">limit ${money(b.limit)}</span>` : ''}</h2>
      ${Object.keys(b.offers).length ? `<div class="choices">${Object.entries(b.offers).map(([k, o]) => `<button class="choice" data-loan="${k}"><b>${k === 'variable' ? 'Variable rate' : 'Fixed for ' + o.months / 12 + ' year' + (o.months > 12 ? 's' : '')} · ${o.rate.toFixed(2)}%</b><span class="small muted">${o.months} months${k === 'variable' ? ', follows the central bank' : ', 2% fee if repaid early'}</span></button>`).join('')}</div>` : `<div class="empty">The bank does not lend to companies with rating ${esc(b.rating)}.</div>`}</div></div>
    <div class="panel"><h2>Your loans</h2>${table(['Loan', 'Type', 'Taken', 'Borrowed', 'Owed', 'Rate', 'Installment', 'Months left', ''], loans.map((l) => tr([l.id, badge(l.type === 'fixed' ? 'scheduled' : 'open', l.type), esc(fmtDay(l.start)), { r: money(l.original) }, { r: `<b>${money(l.principal)}</b>` }, l.rate.toFixed(2) + '%', { r: money(l.payment) + '/mo' }, l.months_left, `<button class="btn sm" data-repay="${l.id}">Repay…</button>`])), { empty: 'No loans.' })}
    ${b.holiday_until >= S.day ? `<p class="small">Payment holiday until ${esc(fmtDay(b.holiday_until, true))}.</p>` : ''}</div>`;
  $$('[data-loan]', pc).forEach((btn) => { btn.onclick = async () => { const o = b.offers[btn.dataset.loan]; const v = await form(`Loan at ${o.rate.toFixed(2)}%`, [{ name: 'a', label: `Amount (up to ${money(b.limit)})`, type: 'number', value: Math.min(20000, b.limit), min: 1000, step: 1000 }], 'Take loan', `Installment for €10,000 over ${o.months} months: about ${money(10000 * (o.rate / 1200) / (1 - Math.pow(1 + o.rate / 1200, -o.months)))} per month.`); if (v) run(`loan ${v.a} ${btn.dataset.loan}`); }; });
  $$('[data-repay]', pc).forEach((btn) => { btn.onclick = async () => { const l = b.loans[btn.dataset.repay]; const v = await form('Repay ' + l.id, [{ name: 'a', label: `Amount (owed ${money(l.principal)})`, type: 'number', value: Math.min(Math.floor(l.principal), Math.max(0, Math.floor(c.cash))) }], 'Repay', l.type === 'fixed' ? 'Early repayment of a fixed loan costs a 2% fee.' : ''); if (v) run(`repay ${l.id} ${v.a >= l.principal ? 'all' : v.a}`); }; });
  $('#talkBtn').onclick = () => {
    const m = modal({ title: 'Talk to the bank', body: `<div class="choices">
      <button class="choice" data-t="postpone"><b>Postpone the bankruptcy hearing</b><span class="small muted">Buys 20 working days, at most twice. The bank looks at your invoices and open work.</span></button>
      <button class="choice" data-t="holiday"><b>Payment holiday</b><span class="small muted">No installments for 3 months, once a year. Interest is added to the loan.</span></button>
      <button class="choice" data-t="overdraft"><b>Raise the overdraft limit</b><span class="small muted">+€10,000 if your rating allows it.</span></button>
      <button class="choice" data-t="restructure"><b>Restructure your debt</b><span class="small muted">Turns a negative balance into a 5-year loan and clears missed payments.</span></button></div>` });
    $$('[data-t]', m.el).forEach((x) => { x.onclick = () => { m.close(); run('bank talk ' + x.dataset.t, { show: 'modal', title: 'The bank' }); }; });
  };
});

// ================================================================ TAXES
route(/^\/taxes$/, () => {
  const c = co(); const t = c.tax;
  const rets = sortBy(vals(t.returns), (r) => -r.created);
  const bills = vals(t.bills).filter((b) => b.status === 'unpaid');
  const pc = page('Taxes', `<button class="btn" data-run="tax file all">File all returns</button><button class="btn" data-run="tax pay all">Pay all tax bills</button><button class="btn ${t.accountant ? '' : 'primary'}" data-run="accountant ${t.accountant ? 'off' : 'on'}">${t.accountant ? 'Stop accountant' : 'Hire accountant (€300/mo)'}</button>`);
  pc.innerHTML = `<p class="muted small" style="margin-top:-6px">VAT every quarter, payroll tax every month, corporate income tax every year. Filing or paying late costs fines and can lead to audits. ${t.accountant ? '<b>Your accountant handles it.</b>' : ''} Estimated owed: <b>${money(t.liabilities)}</b>.</p>
    <div class="grid2"><div class="panel"><h2>Returns</h2>${table(['Return', 'What', 'Amount', 'Deadline', 'Status', ''], rets.slice(0, 30).map((r) => tr([r.id, esc(r.label), { r: money(r.amount) }, r.status === 'open' && r.deadline < S.day ? `<b class="t-red">${esc(fmtDay(r.deadline))}</b>` : esc(fmtDay(r.deadline)), badge(r.status === 'open' ? (r.deadline < S.day ? 'overdue' : 'open') : 'paid', r.status), r.status === 'open' || r.status === 'estimated' ? `<button class="btn sm" data-run="tax file ${r.id}">File</button>` : ''])), { empty: 'No returns yet.' })}</div>
    <div class="panel"><h2>Tax bills</h2>${table(['Bill', 'What', 'Amount', 'Due', ''], bills.map((b) => tr([b.id, esc(b.text), { r: money(b.amount) }, b.due < S.day ? `<b class="t-red">${esc(fmtDay(b.due))}</b>` : esc(fmtDay(b.due)), `<button class="btn sm" data-run="tax pay ${b.id}">Pay</button>`])), { empty: 'No unpaid tax bills.' })}</div></div>`;
});

// ================================================================ MAP
route(/^\/map(?:\/(.+))?$/, (city) => {
  const c = co();
  if (city && ST.cities[city]) {
    const here = vals(c.customers).filter((x) => x.city === city);
    const lay = ST.layouts[city];
    const pc = page(`${esc(city)} <span class="muted small" style="font-weight:400">${['', 'village', 'small town', 'town', 'city', 'capital'][ST.city_size[city] || 2]} · ${c._distances[city]} km from HQ${ST.lez.includes(city) ? ' · zero-emission zone possible' : ''}</span>`, `<button class="btn" data-run="prospect ${q(city)}">☎ Cold call in ${esc(city)}</button>`, `<a href="#/map">Map of Kaldoria</a> › ${esc(city)}`);
    pc.innerHTML = `<div class="map-wrap"><div><div class="map-box" id="cityBox"></div>
      <div class="legend"><span><i style="background:#d9a382"></i>houses</span><span><i style="background:#a89cc8"></i>apartment blocks</span><span><i style="background:#86b7d1"></i>offices</span><span><i style="background:#b9bcb4"></i>industry</span><span><i style="background:#1e8a93;border-radius:50%"></i>your customer</span><span><i style="background:#d98a1c;border-radius:50%"></i>customer with active work</span><span><i style="background:#f0b429;border-radius:50%"></i>your HQ</span></div></div>
      <div><div class="panel"><h2>Your customers here (${here.length})</h2><div class="city-list">${here.map((x) => `<a href="#/customers/${x.id}"><span>${esc(x.name)}<br><span class="small muted">${esc(x.street)}</span></span><span class="small muted">${esc(x.building || '')}${x.floor ? ' ' + x.floor : ''}</span></a>`).join('') || '<div class="empty">No customers yet.</div>'}</div></div>
      <div class="panel"><h2>Districts</h2>${lay.map((d) => `<div style="margin-bottom:8px"><b>${esc(d.name)}</b> <span class="small muted">${esc((KIND[d.kind] || {}).label || d.kind)}</span><div class="small muted">${d.streets.map((s) => esc(s.street) + (s.type === 'apartment' ? ` (${s.floors} floors)` : '')).join(' · ')}</div></div>`).join('')}</div></div></div>`;
    mountCityMap($('#cityBox'), city, (cu) => { location.hash = '#/customers/' + cu; });
    return;
  }
  const pc = page(`Map of the ${esc(ST.country)}`);
  const list = sortBy(Object.keys(ST.cities), (n) => c._distances[n]);
  pc.innerHTML = `<div class="map-wrap"><div><div class="map-box" id="countryBox"></div>
    <div class="legend"><span><i style="background:#f0b429;border-radius:50%"></i>your HQ</span><span><i style="background:#1e8a93;border-radius:50%"></i>number of customers</span><span><i style="border:2px dashed #1e8a93;background:none"></i>active work</span><span><i style="background:#f0b429"></i>main road</span><span><i style="background:#d0553f;transform:rotate(45deg)"></i>other players</span><span><i style="border:1.5px dashed #2e8b57;background:none;border-radius:50%"></i>zero-emission zone (when in force)</span><span>scroll to zoom · drag to move · click a city</span></div></div>
    <div class="panel"><h2>Cities</h2><div class="city-list">${list.map((n) => { const k = vals(c.customers).filter((x) => x.city === n).length; return `<a href="#/map/${encodeURIComponent(n)}"><span>${n === c.hq ? '⌂ ' : ''}<b>${esc(n)}</b>${ST.lez.includes(n) ? ' <span class="chip">ZE</span>' : ''}</span><span class="small muted">${k ? k + ' cust. · ' : ''}${c._distances[n]} km</span></a>`; }).join('')}</div></div></div>`;
  mountCountryMap($('#countryBox'), (n) => { location.hash = '#/map/' + encodeURIComponent(n); });
});

// ================================================================ NEWS
route(/^\/news$/, () => {
  const active = Object.entries(S.world.regs).filter(([, r]) => r.active);
  const soon = Object.entries(S.world.regs).filter(([, r]) => !r.active && r.starts != null).sort((a, b) => a[1].starts - b[1].starts);
  const pc = page('News & regulations');
  pc.innerHTML = `<div class="grid2" style="grid-template-columns: 2fr 1fr"><div class="panel"><h2>News</h2><div class="feed" style="max-height:none">${S.world.news.slice().reverse().map((n) => `<div class="item news"><div class="when">${esc(fmtDay(n.day, true))}</div>${gt(n.text)}</div>`).join('')}</div></div>
    <div>${soon.length ? `<div class="panel" style="border-left:4px solid var(--warn, #f0b429)"><h2>Coming regulations</h2>${soon.map(([k, r]) => `<div style="margin-bottom:10px"><b>${esc((ST.regulations[k] || {}).name || k)}</b> ${badge('warning', 'from ' + fmtDay(r.starts))} <span class="small muted">in ${r.starts - S.day} days</span><div class="small muted">${esc((ST.regulations[k] || {}).on || '')}</div><div class="small"><b>Prepare:</b> ${esc((ST.regulations[k] || {}).prepare || '')}</div></div>`).join('')}</div>` : ''}
    <div class="panel"><h2>Regulations in force</h2>${active.length ? active.map(([k, r]) => `<div style="margin-bottom:10px"><b>${esc((ST.regulations[k] || {}).name || k)}</b>${r.until != null ? ` <span class="small muted">until about ${esc(fmtDay(r.until))}</span>` : ''}<div class="small muted">${esc((ST.regulations[k] || {}).on || '')}</div></div>`).join('') : '<div class="empty">No special regulations right now.</div>'}</div>
    <div class="panel"><h2>Product lifecycle</h2><p class="small muted">Systems at end of life (discontinued soon):</p>${vals(S.world.products).filter((m) => m.status === 'eol').map((m) => `<div class="small">${esc(m.name)} - until ${esc(fmtDay(m.discontinue_day))}</div>`).join('') || '<div class="small muted">none</div>'}</div></div></div>`;
});

// ================================================================ GROUP & MARKET
route(/^\/market$/, () => {
  const c = co();
  const mine = S.companies.filter((x) => x.mine);
  const others = S.companies.filter((x) => !x.mine);
  const pc = page('Group & market', `<button class="btn primary" id="foundBtn">＋ Found a sister company</button>`);
  pc.innerHTML = `<div class="panel"><h2>Your companies</h2>${table(['ID', 'Name', 'HQ', 'Fields', 'Staff', 'Reputation', 'Value', ''], mine.map((x) => tr([x.id, `<b>${esc(x.name)}</b>${x.id === c.id ? ' ' + badge('active', 'managing') : ''}`, esc(x.hq), esc(x.fields.map(fieldName).join(', ')), x.staff, x.reputation, { r: money(x.value) },
      x.id !== c.id ? `<button class="btn sm" data-run="switch ${x.id}">Manage</button> <button class="btn sm" data-transfer="${x.id}">Transfer cash</button>` : ''])))}</div>
    <div class="panel"><h2>Businesses for sale</h2>${table(['ID', 'Name', 'City', 'Fields', 'Staff', 'Reputation', 'Asking', ''], S.world.market.map((b) => tr([b.id, `<b>${esc(b.name)}</b>`, esc(b.city || '-'), esc(b.fields.map(fieldName).join(', ')), b.staff, b.reputation ?? '-', { r: money(b.asking) }, `<button class="btn sm" data-val="${b.id}">Valuation</button> <button class="btn sm primary" data-offer="${b.id}" data-ask="${b.asking}">Make offer</button>`])), { empty: 'Nothing for sale right now.' })}
      <p class="small muted">The asking price is what the owner wants, not what the company is worth. A valuation shows the real value, including debts, the state of the vans and loyal customers that the advert does not mention.</p></div>
    ${vals(c.valuations || {}).length ? `<div class="panel"><h2>Valuations</h2>${table(['Report', 'Company', 'Ordered', 'Fair value', 'Asking', 'Status', ''], sortBy(vals(c.valuations), (v) => -v.ordered).map((v) => tr([v.id, `<b>${esc(v.name)}</b>`, esc(fmtDay(v.ordered)), { r: v.report ? money(v.report.fair) : '-' }, { r: v.report && v.report.asking ? money(v.report.asking) : '-' },
      v.status === 'ready' ? badge('active', 'ready') : v.status === 'pending' ? badge('pending', 'ready ' + fmtDay(v.ready)) : badge('cancelled', v.status), v.status === 'ready' ? `<button class="btn sm primary" data-valrep="${v.id}">Read report</button>` : ''])))}</div>` : ''}
    ${others.length ? `<div class="panel"><h2>Other players' companies</h2>${table(['ID', 'Name', 'Owner', 'HQ', 'Fields', 'Staff', 'Est. value', ''], others.map((x) => tr([x.id, `<b>${esc(x.name)}</b>`, esc(x.owner_name), esc(x.hq), esc(x.fields.map(fieldName).join(', ')), x.staff, { r: money(x.value) }, `<button class="btn sm" data-val="${x.id}">Valuation</button> <button class="btn sm" data-offer="${x.id}" data-ask="${x.value}">Make offer</button> <button class="btn sm" data-run="inspect ${x.id}" data-show="modal">Inspect</button>`])))}</div>` : ''}
    <div class="panel"><h2>Offers</h2>${table(['Offer', 'Buyer', 'Company', 'Price', 'Status', ''], S.world.offers.map((o) => { const iAmSeller = mine.some((x) => x.id === o.target); return tr([o.id, esc((S.companies.find((x) => x.id === o.buyer) || {}).name || o.buyer), esc((S.companies.find((x) => x.id === o.target) || {}).name || (S.world.market.find((x) => x.id === o.target) || {}).name || o.target), { r: money(o.price) }, badge(o.status),
      ['pending', 'countered'].includes(o.status) ? `<button class="btn sm ok" data-run="accept ${o.id}">Accept</button> <button class="btn sm" data-counter-of="${o.id}" data-p="${o.price}">Counter</button> <button class="btn sm danger" data-run="decline ${o.id}">Decline</button>` : '']); }), { empty: 'No offers.' })}</div>`;
  $$('[data-offer]', pc).forEach((b) => { b.onclick = async () => { const v = await form('Make an offer', [{ name: 'p', label: 'Price', type: 'number', value: Math.round(+b.dataset.ask || 50000) }], 'Send offer', 'Paid by the company you are managing now.'); if (v) run(`offer ${b.dataset.offer} ${v.p}`); }; });
  $$('[data-val]', pc).forEach((b) => { b.onclick = async () => { const id = b.dataset.val; const name = ((S.world.market.find((x) => x.id === id) || S.companies.find((x) => x.id === id)) || {}).name || id;
    if (await confirmBox(`Have ${name} valued by Kaldor Valuation & Advisory? The fee is ${money((c._valuation_fees || {})[id] || 450)}; the report arrives by mail in 2-4 working days.`, 'Order valuation')) run(`valuation ${id}`); }; });
  $$('[data-valrep]', pc).forEach((b) => { b.onclick = () => valuationDialog(b.dataset.valrep); });
  $$('[data-transfer]', pc).forEach((b) => { b.onclick = async () => { const v = await form('Transfer cash', [{ name: 'a', label: 'Amount', type: 'number', value: 10000 }], 'Transfer'); if (v) run(`transfer ${v.a} ${b.dataset.transfer}`); }; });
  $$('[data-counter-of]', pc).forEach((b) => { b.onclick = async () => { const v = await form('Counter offer', [{ name: 'p', label: 'Price', type: 'number', value: Math.round(+b.dataset.p * 1.15) }], 'Send'); if (v) run(`counter ${b.dataset.counterOf} ${v.p}`); }; });
  $('#foundBtn').onclick = async () => { const v = await form('Found a sister company', [{ name: 'n', label: 'Name', wide: true }, { name: 'f', label: 'Field', type: 'select', options: c.fields.map((f) => [f, fieldName(f)]) }, { name: 'city', label: 'City', type: 'select', value: c.hq, options: Object.keys(ST.cities).sort().map((x) => [x, x]) }, { name: 'cap', label: 'Starting capital (from this company)', type: 'number', value: 20000 }], 'Found'); if (v && v.n) run(`found ${v.n} | ${v.f} | ${v.city} | ${v.cap}`); };
});

function valuationDialog(id) {
  const v = co().valuations[id]; const r = v.report;
  const diff = r.asking ? Math.round(((r.asking - r.fair) / (r.fair || 1)) * 100) : null;
  modal({ title: `Valuation ${v.id}: ${v.name}`, wide: true,
    body: `<div class="grid4" style="margin-bottom:12px"><div class="kpi"><div class="v">${money(r.fair)}</div><div class="l">Fair value</div></div><div class="kpi"><div class="v">${money(r.low)} - ${money(r.high)}</div><div class="l">Range</div></div>
      ${r.asking ? `<div class="kpi"><div class="v">${money(r.asking)}</div><div class="l">Asking price</div></div><div class="kpi"><div class="v ${diff > 5 ? 't-red' : 't-green'}">${diff > 0 ? '+' : ''}${diff}%</div><div class="l">Asking vs value</div></div>` : ''}</div>
      ${table(['Item', 'Value'], r.items.map(([k, x]) => tr([esc(k), { r: `<span class="${x < 0 ? 't-red' : ''}">${money(x)}</span>` }])))}
      <div class="update-note" style="margin-top:12px">${esc(r.advice)}</div>`,
    buttons: [{ label: 'Close' }, ...(S.world.market.some((x) => x.id === v.target) ? [{ label: 'Make offer', cls: 'primary', onClick: async (close) => { close(); const f = await form('Make an offer for ' + v.name, [{ name: 'p', label: 'Price', type: 'number', value: Math.round(r.fair / 1000) * 1000 }], 'Send offer'); if (f) run(`offer ${v.target} ${f.p}`); } }] : [])] });
}

// ================================================================ WORKSHOP
route(/^\/workshop$/, () => {
  const c = co(); const W = c._workshop || { designs: [], sales: [], can: [] };
  const pc = page('Workshop - your own systems', W.can.length ? '<button class="btn primary" id="newDesign">＋ New design</button>' : '');
  const qName = { basic: 'Basic', standard: 'Standard', premium: 'Premium' };
  const stock = W.designs.reduce((a, d) => a + d.stock * d.parts, 0);
  const kpi = (v, l) => `<div class="kpi"><div class="v">${v}</div><div class="l">${l}</div></div>`;
  pc.innerHTML = `<div class="grid4" style="margin-bottom:14px">${kpi(W.designs.filter((d) => d.status === 'ready').length, 'Own systems')}${kpi(W.designs.reduce((a, d) => a + d.stock, 0), 'Units in stock')}${kpi(money(stock), 'Stock at cost price')}${kpi(money(W.designs.reduce((a, d) => a + d.revenue, 0)), 'Wholesale revenue')}</div>
    <div class="panel flush">${table(['System', 'Quality', 'Status', 'Parts / unit', 'In stock', 'Being built', 'Your price', 'Brands cost', 'Demand', 'Sold', ''], W.designs.map((d) => tr([
      `<b>${esc(d.name)}</b><br><span class="small muted">${esc((ST.categories[d.category] || {}).name || d.category)} · ${d.id}</span>`, esc(qName[d.quality]),
      d.status === 'ready' ? badge('active', 'ready') : badge('scheduled', 'developing until ' + fmtDay(d.ready)), { r: money(d.parts) }, { r: `<b>${d.stock}</b>` }, { r: d._building || '-' },
      { r: d.price ? money(d.price) : '<span class="muted">not offered</span>' }, { r: money(d._market) },
      d.price ? (d._chance > 0.4 ? '<span class="t-green">high</span>' : d._chance > 0.2 ? 'medium' : d._chance > 0 ? '<span class="t-yellow">low</span>' : '<span class="t-red">none</span>') : '-', { r: d.sold },
      d.status === 'ready' ? `<button class="btn sm" data-bld="${d.id}">Build</button> <button class="btn sm ${d.price ? '' : 'primary'}" data-rtl="${d.id}">${d.price ? 'Price' : 'Sell to companies'}</button>` : ''])),
      { empty: W.can.length ? 'Design a system of your own with New design: you pay the development once, then build units from parts and sell them to other companies.' : 'You need a license for a technical field first.' })}</div>
    <p class="small muted">Other installation companies and shops order your systems when your price is good compared with the brands they normally buy, and when your quality and reputation are good. Orders are shipped from your stock and invoiced automatically.</p>
    <div class="panel"><h2>Wholesale orders</h2>${table(['Date', 'Buyer', 'System', 'Qty', 'Price', 'Total', 'Invoice'], W.sales.slice().reverse().map((x) => tr([esc(fmtDay(x.day)), esc(x.buyer), esc(x.name), { r: x.qty }, { r: money(x.price) }, { r: money(x.price * x.qty) }, x.invoice])), { empty: 'No orders yet.' })}</div>`;
  if ($('#newDesign')) $('#newDesign').onclick = async () => {
    const v = await form('Design a system of your own', [{ name: 'cat', label: 'System', type: 'select', wide: true, options: W.can.map((x) => [x.cat, `${x.name} (brands cost ${money(x.market)})`]) },
      { name: 'q', label: 'Quality', type: 'select', options: [['basic', 'Basic - cheap parts, buyers like it less'], ['standard', 'Standard'], ['premium', 'Premium - dear parts, buyers like it more']], value: 'standard' },
      { name: 'n', label: 'Name (optional)', wide: true }], 'Start development', '<span id="dsgInfo"></span>', {
      onOpen: (bg) => { const upd = () => { const x = W.can.find((k) => k.cat === $('[name=cat]', bg).value); const q = $('[name=q]', bg).value; if (x) $('#dsgInfo', bg).innerHTML = `Development <b>${money(x.dev[q])}</b>, takes 2-4 weeks. Parts about <b>${money(x.parts[q])}</b> per unit, ${x.hours} hour(s) to build one. Comparable brands cost installers ${money(x.market)}.`; }; $$('select', bg).forEach((s) => { s.onchange = upd; }); upd(); } });
    if (v) run(`design ${v.cat} ${v.q}${v.n ? ' ' + v.n : ''}`);
  };
  $$('[data-bld]', pc).forEach((b) => { b.onclick = async () => { const d = W.designs.find((x) => x.id === b.dataset.bld);
    const v = await form('Build ' + d.name, [{ name: 'q', label: 'Units', type: 'number', value: 10, min: 1, max: 200 }], 'Build', `Parts ${money(d.parts)} per unit, paid now. About ${d.hours} hour(s) of work per unit in your workshop.`); if (v) run(`build ${d.id} ${v.q}`); }; });
  $$('[data-rtl]', pc).forEach((b) => { b.onclick = async () => { const d = W.designs.find((x) => x.id === b.dataset.rtl);
    const v = await form('Sell ' + d.name + ' to other companies', [{ name: 'p', label: 'Price per unit excl. VAT (0 = stop selling)', type: 'number', value: d.price || Math.round(d._market * 0.9) }], 'Save', `Comparable brands cost installers ${money(d._market)}; your parts cost ${money(d.parts)}. Lower than the brands sells faster.`);
    if (v) run(`retail ${d.id} ${+v.p > 0 ? v.p : 'off'}`); }; });
});

// ================================================================ TENDERS
route(/^\/tenders$/, () => {
  const c = co();
  const pc = page('Public tenders');
  pc.innerHTML = `<p class="muted small" style="margin-top:-6px">Large public jobs. The lowest bid under the hidden maximum wins at the deadline.</p><div class="panel flush">${table(['Tender', 'Title', 'City', 'Field', 'Deadline', 'Est. value', 'Bids', 'Your bid', 'Status', ''], S.world.tenders.map((t) => { const f = (ST.jobs[t.job] || {}).field; const can = c.fields.includes(f);
    return tr([t.id, `<b>${esc(t.title)}</b>`, esc(t.city), esc(fieldName(f)), esc(fmtDay(t.deadline)), { r: money(t.fair) }, t._bids, t._my_bid ? money(t._my_bid) : '-', badge(t.status, t.winner ? 'won by ' + ((S.companies.find((x) => x.id === t.winner) || {}).name || t.winner) : null),
      t.status === 'open' && can ? `<button class="btn sm primary" data-bid="${t.id}" data-fair="${t.fair}">Bid…</button>` : t.status === 'open' ? '<span class="small muted">no license</span>' : '']); }), { empty: 'No tenders at the moment.' })}</div>`;
  $$('[data-bid]', pc).forEach((b) => { b.onclick = async () => { const v = await form('Bid on ' + b.dataset.bid, [{ name: 'p', label: 'Your price', type: 'number', value: Math.round(+b.dataset.fair) }], 'Place bid'); if (v) run(`bid ${b.dataset.bid} ${v.p}`); }; });
});

// ================================================================ PLAYERS
route(/^\/players$/, () => {
  const pc = page('Players & leaderboard');
  const board = sortBy(S.companies, (x) => -x.value);
  pc.innerHTML = `${S.mode === 'multi' ? `<div class="panel"><h2>Players</h2>${table(['Player', 'Online', 'Companies', 'Ready'], S.players.map((p) => tr([`<b>${esc(p.name)}</b>${p.id === S.pid ? ' (you)' : ''}`, p.online ? '<span class="t-green">● online</span>' : '<span class="muted">offline</span>', p.companies, p.ready ? '✓' : ''])))}
    <div class="flex" style="margin-top:10px"><input id="chat" placeholder="Message to everybody"><button class="btn primary" id="chatBtn">Send</button></div>
    ${SESSION && SESSION.host ? `<div class="flex" style="margin-top:10px"><span class="small muted">Host:</span><button class="btn sm" data-run="/force">End the day for everybody</button><button class="btn sm" data-run="/jump">Jump for everybody</button><button class="btn sm" data-run="/save">Save</button><button class="btn sm" data-run="/info" data-show="modal">Info</button></div>` : ''}</div>` : ''}
    <div class="panel"><h2>Leaderboard</h2>${table(['#', 'Company', 'Owner', 'HQ', 'Fields', 'Staff', 'Reputation', 'Value'], board.map((x, i) => tr([i + 1, `<b>${esc(x.name)}</b>`, esc(x.owner_name), esc(x.hq), esc(x.fields.map(fieldName).join(', ')), x.staff, x.reputation, { r: money(x.value) }])))}</div>`;
  if ($('#chatBtn')) { const send = () => { const v = $('#chat').value.trim(); if (v) run('say ' + v); }; $('#chatBtn').onclick = send; $('#chat').onkeydown = (e) => { if (e.key === 'Enter') send(); }; }
});

// ================================================================ CONSOLE & HELP
route(/^\/console$/, () => {
  const pc = page('Command line', `<button class="btn" data-run="help" data-show="modal">All commands</button>`);
  pc.innerHTML = `<p class="small muted" style="margin-top:-6px">Every action in the game is a command, the same as in the text version. Buttons send these commands for you; here you can type them yourself.</p>
    <div class="console" id="con">${CONSOLE.slice(-200).map((e) => (e.cmd ? `<div class="cmd">› ${esc(e.cmd)}</div>` : `<pre class="gt">${gt(e.out)}</pre>`)).join('') || '<pre class="gt">Type a command below, for example: status, requests, help quote</pre>'}</div>
    <div class="console-in"><input id="conIn" placeholder="command…" autocomplete="off" spellcheck="false"><button class="btn primary" id="conGo">Run</button></div>`;
  const con = $('#con'); con.scrollTop = con.scrollHeight;
  const go = () => { const v = $('#conIn').value.trim(); if (!v) return; HIST.push(v); HI = HIST.length; run(v, { show: 'none' }).then(() => { const i = $('#conIn'); if (i) i.focus(); }); };
  $('#conGo').onclick = go;
  $('#conIn').onkeydown = (e) => { if (e.key === 'Enter') go(); else if (e.key === 'ArrowUp') { if (HI > 0) { HI--; e.target.value = HIST[HI]; } e.preventDefault(); } else if (e.key === 'ArrowDown') { if (HI < HIST.length) { HI++; e.target.value = HIST[HI] || ''; } e.preventDefault(); } };
  setTimeout(() => $('#conIn') && $('#conIn').focus(), 30);
});
route(/^\/help$/, async () => {
  const pc = page('Guide & help');
  pc.innerHTML = '<div class="empty">Loading…</div>';
  const [g, h] = await Promise.all([api.post('cmd', { lines: ['guide'], state: false }), api.post('cmd', { lines: ['help'], state: false })]);
  if (location.hash !== '#/help') return;
  pc.innerHTML = `<div class="grid2"><div class="panel"><h2>How to run your company</h2><pre class="gt">${gt(g.out)}</pre></div><div class="panel"><h2>All commands</h2><pre class="gt">${gt(h.out)}</pre></div></div>`;
});
