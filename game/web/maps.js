/* Control your Company - the Republic of Kaldoria drawn as real maps.
   Everything is generated from the city list and each city's layout, so every
   player sees exactly the same country. */
'use strict';

function rng(seedStr) {
  let h = 1779033703 ^ seedStr.length;
  for (let i = 0; i < seedStr.length; i++) { h = Math.imul(h ^ seedStr.charCodeAt(i), 3432918353); h = (h << 13) | (h >>> 19); }
  let a = h >>> 0;
  return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
function smoothPath(pts) {
  // Catmull-Rom spline through the points, as cubic bezier curves
  let d = `M${pts[0][0]},${pts[0][1]}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
    d += ` C${(p1[0] + (p2[0] - p0[0]) / 6).toFixed(1)},${(p1[1] + (p2[1] - p0[1]) / 6).toFixed(1)} ${(p2[0] - (p3[0] - p1[0]) / 6).toFixed(1)},${(p2[1] - (p3[1] - p1[1]) / 6).toFixed(1)} ${p2[0]},${p2[1]}`;
  }
  return d;
}
const dist2 = (a, b) => (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2;

// ------------------------------------------------------------------ country geometry (cached)
let GEO = null;
function geo() {
  if (GEO) return GEO;
  const R = rng('kaldoria-land');
  const cities = ST.cities;
  const names = Object.keys(cities);
  const blobs = [];
  for (const n of names) blobs.push([cities[n][0], cities[n][1], 30 + (ST.city_size[n] || 2) * 4]);
  const roads = []; const seen = new Set();
  for (const a of names) {
    const near = names.filter((b) => b !== a).sort((x, y) => dist2(cities[a], cities[x]) - dist2(cities[a], cities[y])).slice(0, 2);
    for (const b of near) {
      const key = [a, b].sort().join('|'); if (seen.has(key)) continue; seen.add(key);
      const big = (ST.city_size[a] || 2) >= 3 && (ST.city_size[b] || 2) >= 3;
      const [x1, y1] = cities[a], [x2, y2] = cities[b];
      const len = Math.hypot(x2 - x1, y2 - y1);
      const bend = (R() - 0.5) * len * 0.25;
      roads.push({ a, b, big, d: `M${x1},${y1} Q${(x1 + x2) / 2 - ((y2 - y1) / len) * bend},${(y1 + y2) / 2 + ((x2 - x1) / len) * bend} ${x2},${y2}` });
      for (let t = 0.2; t < 1; t += 0.2) blobs.push([x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, 24]);
    }
  }
  for (let i = 0; i < 26; i++) {
    const c = cities[names[Math.floor(R() * names.length)]];
    const ang = R() * Math.PI * 2, d = 18 + R() * 34;
    blobs.push([c[0] + Math.cos(ang) * d, c[1] + Math.sin(ang) * d, 12 + R() * 16]);
  }
  const onLand = (x, y, margin = 0.78) => blobs.some(([bx, by, r]) => (x - bx) ** 2 + (y - by) ** 2 < (r * margin) ** 2);
  const nearCity = (x, y, d) => names.some((n) => dist2(cities[n], [x, y]) < d * d);
  const forests = [], hills = [], lakes = [];
  for (let i = 0; i < 900 && forests.length < 70; i++) {
    const x = -20 + R() * 290, y = -10 + R() * 290;
    if (onLand(x, y, 0.7) && !nearCity(x, y, 13)) forests.push([x, y, 1.6 + R() * 1.6]);
  }
  for (let i = 0; i < 600 && hills.length < 26; i++) {
    const x = 150 + R() * 110, y = 10 + R() * 200;
    if (onLand(x, y, 0.65) && !nearCity(x, y, 15)) hills.push([x, y, 3 + R() * 3]);
  }
  for (let i = 0; i < 400 && lakes.length < 4; i++) {
    const x = R() * 240, y = R() * 260;
    if (onLand(x, y, 0.55) && !nearCity(x, y, 20)) lakes.push([x, y, 3 + R() * 4, 2 + R() * 2.5]);
  }
  const rivers = [
    [[214, 92], [184, 118], [150, 132], [118, 146], [86, 158], [52, 172], [8, 178]],
    [[176, 26], [150, 52], [116, 84], [86, 70], [60, 54], [34, 26], [20, 2]],
    [[188, 200], [170, 226], [158, 262], [150, 300]],
  ].map(smoothPath);
  GEO = { blobs, roads, forests, hills, lakes, rivers, onLand };
  return GEO;
}

// ------------------------------------------------------------------ pan & zoom for an svg
function panZoom(svg, vb) {
  let [x, y, w, h] = vb; const W0 = w;
  const set = () => svg.setAttribute('viewBox', `${x} ${y} ${w} ${h}`);
  const pt = (e) => { const r = svg.getBoundingClientRect(); return [x + ((e.clientX - r.left) / r.width) * w, y + ((e.clientY - r.top) / r.height) * h]; };
  const zoom = (f, cx, cy) => { const nw = Math.max(W0 / 6, Math.min(W0 * 1.2, w * f)); const k = nw / w; x = cx - (cx - x) * k; y = cy - (cy - y) * k; w = nw; h = h * k; set(); };
  svg.addEventListener('wheel', (e) => { e.preventDefault(); const [cx, cy] = pt(e); zoom(e.deltaY > 0 ? 1.18 : 1 / 1.18, cx, cy); }, { passive: false });
  let drag = null;
  svg.addEventListener('pointerdown', (e) => { if (e.button !== 0) return; drag = { sx: e.clientX, sy: e.clientY, x, y, moved: false }; });
  window.addEventListener('pointermove', (e) => { if (!drag) return; const r = svg.getBoundingClientRect(); const dx = ((e.clientX - drag.sx) / r.width) * w, dy = ((e.clientY - drag.sy) / r.height) * h; if (Math.abs(e.clientX - drag.sx) + Math.abs(e.clientY - drag.sy) > 4) drag.moved = true; x = drag.x - dx; y = drag.y - dy; set(); });
  window.addEventListener('pointerup', () => { if (drag && drag.moved) svg.dataset.dragged = '1'; drag = null; setTimeout(() => { delete svg.dataset.dragged; }, 50); });
  return { zoomIn: () => zoom(1 / 1.4, x + w / 2, y + h / 2), zoomOut: () => zoom(1.4, x + w / 2, y + h / 2), reset: () => { [x, y, w, h] = vb; set(); } };
}

// ------------------------------------------------------------------ country map
function countryMapSvg(opts = {}) {
  const G = geo();
  const c = co();
  const cities = ST.cities;
  const dark = document.documentElement.dataset.theme === 'dark';
  const col = dark ? { sea: '#10282d', shallow: '#17393f', land: '#26403a', land2: '#2d4a42', road: '#8a9a8a', big: '#c99a3a', text: '#e2ecec', river: '#2f6c7a', forest: '#2f5a3e', hill: '#5b5a44', halo: '#10282d' }
    : { sea: '#a9d3dc', shallow: '#c3e2e8', land: '#e9eedc', land2: '#dfe8cf', road: '#ffffff', big: '#f0b429', text: '#1f3236', river: '#7fbfd0', forest: '#a8c79a', hill: '#cbbf9a', halo: '#f4f7ee' };
  const custCount = {}; const woCount = {};
  if (c) {
    for (const cu of vals(c.customers)) custCount[cu.city] = (custCount[cu.city] || 0) + 1;
    for (const w of vals(c.workorders)) if (['planning', 'scheduled', 'in_progress', 'subcontracted'].includes(w.status)) { const ct = cust(w.customer).city; woCount[ct] = (woCount[ct] || 0) + 1; }
  }
  const lez = S.world.regs.lez && S.world.regs.lez.active;
  const others = S.companies.filter((x) => !x.mine);
  const myHqs = S.companies.filter((x) => x.mine).map((x) => x.hq);
  const pcol = ['#d0553f', '#6a52b3', '#2e8b57', '#c2410c'];
  const ownerIdx = {}; S.players.forEach((p, i) => { ownerIdx[p.id] = i; });
  let s = `<svg viewBox="-40 -30 330 330" xmlns="http://www.w3.org/2000/svg" class="country-svg" font-family="Segoe UI, system-ui, sans-serif">
  <defs>
    <filter id="goo" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur in="SourceGraphic" stdDeviation="6" result="b"/><feColorMatrix in="b" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 30 -14"/></filter>
    <pattern id="waves" width="14" height="8" patternUnits="userSpaceOnUse"><path d="M0 4 Q3.5 1 7 4 T14 4" fill="none" stroke="${dark ? '#1b3a40' : '#9cc9d3'}" stroke-width=".6"/></pattern>
    <radialGradient id="landShade" cx="50%" cy="45%" r="60%"><stop offset="0" stop-color="${col.land}"/><stop offset="1" stop-color="${col.land2}"/></radialGradient>
  </defs>
  <rect x="-60" y="-60" width="400" height="420" fill="${col.sea}"/><rect x="-60" y="-60" width="400" height="420" fill="url(#waves)" opacity=".7"/>
  <g filter="url(#goo)" fill="${col.shallow}">${G.blobs.map(([x, y, r]) => `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(r + 6).toFixed(1)}"/>`).join('')}</g>
  <g filter="url(#goo)" fill="url(#landShade)">${G.blobs.map(([x, y, r]) => `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}"/>`).join('')}</g>
  <g>${G.lakes.map(([x, y, rx, ry]) => `<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${col.river}" opacity=".9"/>`).join('')}</g>
  <g fill="none" stroke="${col.river}" stroke-width="1.4" stroke-linecap="round">${G.rivers.map((d) => `<path d="${d}"/>`).join('')}</g>
  <g fill="${col.forest}">${G.forests.map(([x, y, r]) => `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" opacity=".85"/>`).join('')}</g>
  <g fill="none" stroke="${col.hill}" stroke-width=".9">${G.hills.map(([x, y, r]) => `<path d="M${(x - r).toFixed(1)},${y.toFixed(1)} L${x.toFixed(1)},${(y - r).toFixed(1)} L${(x + r).toFixed(1)},${y.toFixed(1)}"/>`).join('')}</g>
  <g fill="none" stroke-linecap="round">
    ${G.roads.map((r) => `<path d="${r.d}" stroke="${dark ? '#0d2024' : '#b9b39b'}" stroke-width="${r.big ? 3.6 : 2.4}"/>`).join('')}
    ${G.roads.map((r) => `<path d="${r.d}" stroke="${r.big ? col.big : col.road}" stroke-width="${r.big ? 2.2 : 1.2}"/>`).join('')}
  </g>`;
  // active work: lines from HQ to the customers' cities
  if (c && cities[c.hq]) {
    const [hx, hy] = cities[c.hq];
    for (const [ct, n] of Object.entries(woCount)) {
      if (ct === c.hq || !cities[ct]) continue;
      const [x, y] = cities[ct];
      s += `<path d="M${hx},${hy} L${x},${y}" stroke="#1e8a93" stroke-width="${Math.min(2.8, 0.9 + n * 0.35)}" stroke-dasharray="3 2.5" fill="none" opacity=".85"><title>${n} active work order(s) in ${esc(ct)}</title></path>`;
    }
  }
  for (const n of Object.keys(cities)) {
    const [x, y] = cities[n]; const size = ST.city_size[n] || 2; const r = 2 + size * 0.75;
    const hq = myHqs.includes(n);
    s += `<g class="city-hit" data-city="${esc(n)}">`;
    if (lez && ST.lez.includes(n)) s += `<circle cx="${x}" cy="${y}" r="${r + 5}" fill="#2e8b57" fill-opacity=".1" stroke="#2e8b57" stroke-dasharray="2 1.5" stroke-width=".8"/>`;
    s += `<circle cx="${x}" cy="${y}" r="${r + 9}" fill="transparent"/>`;
    s += `<circle class="city-dot" cx="${x}" cy="${y}" r="${r}" fill="${hq ? '#f0b429' : dark ? '#e2ecec' : '#ffffff'}" stroke="${hq ? '#8a5a00' : '#1b4a52'}" stroke-width="1.6"/>`;
    if (size >= 4) s += `<circle cx="${x}" cy="${y}" r="${r * 0.45}" fill="#1b4a52"/>`;
    if (hq) s += `<path d="M${x - 2.6},${y + 1.6} v-2.4 l2.6,-2 l2.6,2 v2.4 z" fill="#1b4a52"/>`;
    others.filter((o) => o.hq === n).forEach((o, i) => { const k = pcol[(ownerIdx[o.owner] || 0) % 4]; s += `<rect x="${x + r + 1 + i * 4.5}" y="${y - r - 4}" width="3.6" height="3.6" transform="rotate(45 ${x + r + 2.8 + i * 4.5} ${y - r - 2.2})" fill="${k}" stroke="#fff" stroke-width=".5"><title>${esc(o.name)} (${esc(o.owner_name)})</title></rect>`; });
    s += `<text x="${x}" y="${y + r + 7.5}" text-anchor="middle" font-size="${size >= 4 ? 7 : 6}" font-weight="${size >= 4 || hq ? 700 : 600}" fill="${col.text}" stroke="${col.halo}" stroke-width="2.2" paint-order="stroke">${esc(n)}</text>`;
    if (custCount[n]) s += `<g><circle cx="${x - r - 3}" cy="${y - r - 2}" r="3.6" fill="#1e8a93" stroke="#fff" stroke-width=".7"/><text x="${x - r - 3}" y="${y - r - 0.3}" text-anchor="middle" font-size="4.4" font-weight="700" fill="#fff">${custCount[n]}</text></g>`;
    s += `</g>`;
  }
  s += `<g transform="translate(232,262)"><path d="M0,-12 L3,0 L0,-3 L-3,0 Z" fill="${col.text}"/><text y="7" text-anchor="middle" font-size="6" fill="${col.text}">N</text></g>
  <g transform="translate(-28,276)"><rect width="40" height="2.4" fill="${col.text}"/><rect width="20" height="2.4" fill="${col.halo}" stroke="${col.text}" stroke-width=".4"/><text y="-2" font-size="5" fill="${col.text}">0</text><text x="40" y="-2" font-size="5" text-anchor="end" fill="${col.text}">40 km</text></g>
  <text x="-30" y="-18" font-size="9" font-weight="700" fill="${col.text}" opacity=".75" letter-spacing="2">REPUBLIC OF KALDORIA</text></svg>`;
  return s;
}

function mountCountryMap(box, onCity) {
  box.innerHTML = countryMapSvg() + `<div class="zoombar"><button class="btn sm" data-z="in">＋</button><button class="btn sm" data-z="out">－</button><button class="btn sm" data-z="reset">⤢</button></div><div class="map-tip hidden"></div>`;
  const svg = $('svg', box); const pz = panZoom(svg, [-40, -30, 330, 330]);
  $$('[data-z]', box).forEach((b) => { b.onclick = () => pz[b.dataset.z === 'in' ? 'zoomIn' : b.dataset.z === 'out' ? 'zoomOut' : 'reset'](); });
  const tip = $('.map-tip', box);
  $$('.city-hit', svg).forEach((g) => {
    const n = g.dataset.city;
    g.addEventListener('mouseenter', () => {
      const c = co(); const nc = c ? vals(c.customers).filter((x) => x.city === n).length : 0;
      tip.innerHTML = `<b>${esc(n)}</b><br>${['', 'village', 'small town', 'town', 'city', 'capital'][ST.city_size[n] || 2]}${c ? ` · ${c._distances[n]} km from HQ` : ''}<br>${nc} customer(s)${ST.lez.includes(n) ? ' · zero-emission zone possible' : ''}`;
      tip.classList.remove('hidden');
    });
    g.addEventListener('mousemove', (e) => { const r = box.getBoundingClientRect(); tip.style.left = (e.clientX - r.left) + 'px'; tip.style.top = (e.clientY - r.top) + 'px'; });
    g.addEventListener('mouseleave', () => tip.classList.add('hidden'));
    g.addEventListener('click', () => { if (!svg.dataset.dragged) onCity(n); });
  });
}

// ------------------------------------------------------------------ city plan
const KIND = {
  centre: { fill: '#f6e7cf', dfill: '#3b3324', label: 'city centre', note: 'paid parking, slow access' },
  residential: { fill: '#e2efd9', dfill: '#26392a', label: 'family houses' },
  apartments: { fill: '#e7e1f3', dfill: '#2e2a3d', label: 'high-rise living' },
  office: { fill: '#dcebf3', dfill: '#22323b', label: 'offices' },
  industrial: { fill: '#e4e4e0', dfill: '#2f302d', label: 'workshops & warehouses' },
  mixed: { fill: '#f1ecdf', dfill: '#35322a', label: 'mixed houses, flats & shops' },
};

function cityPlan(city) {
  const lay = ST.layouts[city];
  const n = lay.length;
  const cols = n <= 4 ? 2 : 3;
  const rows = Math.ceil(n / cols);
  const BW = 380, BH = 300, GAP = 38;
  // the old town in the middle, harbour districts at the bottom (by the water)
  const order = lay.map((d, i) => i);
  const cells = []; for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) cells.push([r, c]);
  const mid = cells.slice().sort((a, b) => (Math.abs(a[0] - (rows - 1) / 2) + Math.abs(a[1] - (cols - 1) / 2)) - (Math.abs(b[0] - (rows - 1) / 2) + Math.abs(b[1] - (cols - 1) / 2)));
  const harbour = lay.some((d) => /Harbour|Docks/.test(d.name));
  const place = {};
  const free = cells.slice();
  const take = (cell) => { free.splice(free.findIndex((x) => x[0] === cell[0] && x[1] === cell[1]), 1); return cell; };
  place[0] = take(mid[0]);
  lay.forEach((d, i) => { if (i && /Harbour|Docks/.test(d.name)) { const bottom = free.filter((x) => x[0] === rows - 1)[0] || free[0]; place[i] = take(bottom); } });
  order.forEach((i) => { if (!place[i]) place[i] = take(free[0]); });
  const W = cols * BW + (cols + 1) * GAP, H = rows * BH + (rows + 1) * GAP + (harbour ? 70 : 0);
  const blocks = lay.map((d, i) => { const [r, c] = place[i]; return { d, i, x: GAP + c * (BW + GAP), y: GAP + r * (BH + GAP), w: BW, h: BH }; });
  // buildings along streets; remember where every street is for customer pins
  const streetPos = {};
  for (const b of blocks) {
    const k = b.d.streets.length; const top = b.y + 40; const sp = (b.h - 52) / k;
    b.streets = b.d.streets.map((st, j) => {
      const y = top + j * sp + sp - 6; const items = []; const avail = sp - 16;
      let x = b.x + 12;
      if (st.type === 'house') {
        const nH = Math.max(5, Math.min(16, Math.round(st.numbers / 11)));
        for (let q = 0; q < nH; q++) { items.push({ t: 'house', x, y: y - 12, w: 11, h: 10 }); x += 15; }
      } else if (st.type === 'apartment') {
        const hgt = Math.min(avail, 10 + st.floors * 2.4);
        items.push({ t: 'apt', x, y: y - hgt - 2, w: 46, h: hgt, floors: st.floors }); x += 52;
        items.push({ t: 'apt', x, y: y - hgt * 0.8 - 2, w: 34, h: hgt * 0.8, floors: Math.max(3, Math.round(st.floors * 0.8)) }); x += 40;
      } else if (st.type === 'office') {
        const hgt = Math.min(avail, 26);
        items.push({ t: 'office', x, y: y - hgt - 2, w: 74, h: hgt }); x += 80;
      } else {
        const hgt = Math.min(avail, 22);
        items.push({ t: 'ind', x, y: y - hgt - 2, w: 118, h: hgt }); x += 124;
      }
      streetPos[st.street] = { x: (items[0].x + items[items.length - 1].x + items[items.length - 1].w) / 2, y: items[0].y, block: b, st };
      return { st, y, items, labelX: Math.max(x + 4, b.x + 150) };
    });
  }
  return { W, H, blocks, streetPos, harbour };
}

function cityMapSvg(city) {
  const P = cityPlan(city);
  const dark = document.documentElement.dataset.theme === 'dark';
  const c = co();
  const col = dark ? { ground: '#1c2a26', road: '#3b4a4a', roadLine: '#5d6e6e', text: '#dbe6e6', sub: '#93a7a7', sea: '#10282d' }
    : { ground: '#cfe2c2', road: '#ffffff', roadLine: '#c9cfc4', text: '#1f3236', sub: '#5e7276', sea: '#a9d3dc' };
  let s = `<svg viewBox="0 0 ${P.W} ${P.H}" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, system-ui, sans-serif">
    <rect width="${P.W}" height="${P.H}" fill="${col.ground}"/>`;
  if (P.harbour) s += `<rect x="0" y="${P.H - 64}" width="${P.W}" height="64" fill="${col.sea}"/><path d="M0 ${P.H - 64} ${Array.from({ length: Math.ceil(P.W / 40) }, (_, i) => `Q${i * 40 + 20} ${P.H - 70} ${i * 40 + 40} ${P.H - 64}`).join(' ')}" fill="none" stroke="${dark ? '#1b3a40' : '#8fc3cf'}" stroke-width="2"/><text x="${P.W - 16}" y="${P.H - 24}" text-anchor="end" font-size="16" font-style="italic" fill="${dark ? '#4f8a94' : '#4f8a94'}">Harbour</text>`;
  // ring and main roads (the gaps between districts)
  s += `<rect x="${P.blocks.length ? 10 : 0}" y="10" width="${P.W - 20}" height="${P.H - 20 - (P.harbour ? 64 : 0)}" rx="26" fill="none" stroke="${col.road}" stroke-width="16"/>`;
  s += `<rect x="10" y="10" width="${P.W - 20}" height="${P.H - 20 - (P.harbour ? 64 : 0)}" rx="26" fill="none" stroke="${col.roadLine}" stroke-width="1.2" stroke-dasharray="10 8"/>`;
  for (const b of P.blocks) {
    const K = KIND[b.d.kind] || KIND.mixed;
    s += `<g><rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" rx="10" fill="${dark ? K.dfill : K.fill}" stroke="${dark ? '#3a4a4a' : '#ffffff'}" stroke-width="6"/>
      <text x="${b.x + 12}" y="${b.y + 22}" font-size="18" font-weight="700" fill="${col.text}">${esc(b.d.name)}</text>
      <text x="${b.x + b.w - 12}" y="${b.y + 22}" font-size="12" text-anchor="end" fill="${col.sub}">${esc(K.label)}</text>`;
    for (const st of b.streets) {
      s += `<line x1="${b.x + 6}" y1="${st.y}" x2="${b.x + b.w - 6}" y2="${st.y}" stroke="${col.road}" stroke-width="5" stroke-linecap="round"/>`;
      for (const it of st.items) {
        if (it.t === 'house') s += `<path d="M${it.x},${it.y + 4} l${it.w / 2},-5 l${it.w / 2},5 v${it.h - 4} h-${it.w} z" fill="${dark ? '#a5806a' : '#d9a382'}" stroke="${dark ? '#6b5244' : '#a26f52'}" stroke-width=".8"/>`;
        else if (it.t === 'apt') {
          s += `<rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" fill="${dark ? '#6d6487' : '#a89cc8'}" stroke="${dark ? '#4a4360' : '#7a6ca6'}" stroke-width=".8"/>`;
          const fl = Math.min(it.floors, Math.floor(it.h / 3));
          for (let q = 1; q < fl; q++) s += `<line x1="${it.x + 2}" y1="${it.y + (it.h / fl) * q}" x2="${it.x + it.w - 2}" y2="${it.y + (it.h / fl) * q}" stroke="${dark ? '#8f86aa' : '#d8d0ee'}" stroke-width=".7"/>`;
          s += `<text x="${it.x + it.w / 2}" y="${it.y - 2}" font-size="8" text-anchor="middle" fill="${col.sub}">${it.floors} fl.</text>`;
        } else if (it.t === 'office') {
          s += `<rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" rx="2" fill="${dark ? '#3f6a80' : '#86b7d1'}" stroke="${dark ? '#2b4b5c' : '#5a8fab'}" stroke-width=".8"/>`;
          for (let q = 6; q < it.w - 4; q += 9) s += `<line x1="${it.x + q}" y1="${it.y + 3}" x2="${it.x + q}" y2="${it.y + it.h - 3}" stroke="${dark ? '#5e8aa0' : '#c9e3f0'}" stroke-width="1"/>`;
        } else {
          const teeth = Math.floor(it.w / 14);
          s += `<path d="M${it.x},${it.y + it.h} V${it.y + 6} ${Array.from({ length: teeth }, (_, q) => `L${it.x + q * 14 + 10},${it.y} V${it.y + 6}`).join(' ')} H${it.x + it.w} V${it.y + it.h} Z" fill="${dark ? '#6b6e68' : '#b9bcb4'}" stroke="${dark ? '#4c4e4a' : '#8d9088'}" stroke-width=".8"/>`;
        }
      }
      s += `<text x="${st.labelX}" y="${st.y - 5}" font-size="12.5" font-weight="600" fill="${col.sub}">${esc(st.st.street)}</text>`;
    }
    s += `</g>`;
  }
  // parks in the empty spots of the grid
  const usedCells = new Set(P.blocks.map((b) => b.x + ',' + b.y));
  const Rp = rng('park:' + city);
  for (let y = 38; y < P.H - (P.harbour ? 64 : 0) - 100; y += 300 + 38) for (let x = 38; x < P.W - 100; x += 380 + 38) {
    if (usedCells.has(x + ',' + y)) continue;
    s += `<rect x="${x}" y="${y}" width="380" height="300" rx="10" fill="${dark ? '#22382a' : '#b9d9a6'}" stroke="${dark ? '#3a4a4a' : '#ffffff'}" stroke-width="6"/>`;
    s += `<path d="M${x + 30},${y + 260} C${x + 120},${y + 180} ${x + 220},${y + 250} ${x + 350},${y + 120}" fill="none" stroke="${dark ? '#4a5a48' : '#efe6c8'}" stroke-width="7" stroke-linecap="round"/>`;
    s += `<ellipse cx="${x + 250}" cy="${y + 210}" rx="48" ry="26" fill="${dark ? '#2f6c7a' : '#8fc9d8'}"/>`;
    for (let t = 0; t < 34; t++) { const tx = x + 20 + Rp() * 340, ty = y + 40 + Rp() * 240; if ((tx - x - 250) ** 2 / 2500 + (ty - y - 210) ** 2 / 900 < 1.4) continue; s += `<circle cx="${tx.toFixed(0)}" cy="${ty.toFixed(0)}" r="${(6 + Rp() * 7).toFixed(1)}" fill="${dark ? '#355a3c' : '#7fb26a'}" opacity=".9"/>`; }
    s += `<text x="${x + 14}" y="${y + 26}" font-size="18" font-weight="700" fill="${col.text}">${esc(city)} Park</text>`;
  }
  // HQ and customers
  if (c && c.hq === city) {
    const b = P.blocks.find((x) => x.d.kind === 'office') || P.blocks.find((x) => x.d.kind === 'mixed') || P.blocks[0];
    const x = b.x + b.w - 34, y = b.y + b.h - 22;
    s += `<g><title>Your headquarters</title><circle cx="${x}" cy="${y}" r="17" fill="#f0b429" stroke="#8a5a00" stroke-width="2.5"/><path d="M${x - 9},${y + 6} v-8 l9,-8 l9,8 v8 z" fill="#1b4a52"/></g>`;
  }
  const pins = [];
  if (c) {
    const here = vals(c.customers).filter((cu) => cu.city === city);
    const used = {};
    for (const cu of here) {
      const key = Object.keys(P.streetPos).filter((st) => (cu.street || '').includes(st)).sort((a, b) => b.length - a.length)[0];
      if (!key) continue;
      const p = P.streetPos[key]; const k = used[key] = (used[key] || 0) + 1;
      const x = p.x + (k - 1) * 20, y = p.y - 2;
      const active = vals(c.workorders).some((w) => w.customer === cu.id && ['planning', 'scheduled', 'in_progress'].includes(w.status));
      pins.push(cu.id);
      s += `<g class="pin" data-cu="${esc(cu.id)}"><title>${esc(cu.name)} - ${esc(cu.street)}</title><path d="M${x},${y} c-10,-13 -13,-17 -13,-23 a13,13 0 1 1 26,0 c0,6 -3,10 -13,23 z" fill="${active ? '#d98a1c' : '#1e8a93'}" stroke="#fff" stroke-width="2.2"/><circle cx="${x}" cy="${y - 23}" r="5" fill="#fff"/></g>`;
    }
  }
  s += `</svg>`;
  return { svg: s, plan: P, pins };
}

function mountCityMap(box, city, onCustomer) {
  const r = cityMapSvg(city);
  box.innerHTML = r.svg + `<div class="zoombar"><button class="btn sm" data-z="in">＋</button><button class="btn sm" data-z="out">－</button><button class="btn sm" data-z="reset">⤢</button></div>`;
  const svg = $('svg', box); const pz = panZoom(svg, [0, 0, r.plan.W, r.plan.H]);
  $$('[data-z]', box).forEach((b) => { b.onclick = () => pz[b.dataset.z === 'in' ? 'zoomIn' : b.dataset.z === 'out' ? 'zoomOut' : 'reset'](); });
  $$('.pin', svg).forEach((p) => { p.addEventListener('click', () => { if (!svg.dataset.dragged) onCustomer(p.dataset.cu); }); });
  return r;
}

/* A small locator map for one customer: their city plan with only that pin. */
function miniCityMap(cu) {
  if (!ST.layouts[cu.city]) return '';
  const r = cityMapSvg(cu.city);
  return r.svg.replace('<svg ', '<svg style="max-height:260px;width:100%" ');
}
