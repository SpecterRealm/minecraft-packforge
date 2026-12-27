// The ages map (PF-64): every quest chapter as a pill, in the age its items and needs put it, on its path.
// The server works out ages, paths, rows and the rules (tierboard/agemap.py); this file only draws it.
//
// Lines are requirements: a line runs from a chapter to each chapter that needs it. Drawing rules:
//  - a filler row sits above every chapter row; lines turn and cross only there
//  - each line leaves its chapter as its own line; lines out of one chapter never cross (furthest outermost,
//    turns first); lines coming into a chapter sit below lines going out in the same filler row
//  - a line with chapters in the way takes a clear lane or the gap between lanes
//  - layers: path lines are layer 0, every other line a higher one; a line bridges over any line below it, close
//    crossings share one bridge, and two lines never run on top of each other
'use strict';

let _amData = null, _amSel = null;
const AM_COL = {main: '#d9a441', crossover: '#8a93aa', optional: '#8a93aa', mechanical: '#4caf7d', magic: '#d98cff',
                lab: '#4dd0e1', combat: '#ff6b6b'};
const AM_SPARE = ['#f08c3a', '#38bdf8', '#b65fd6', '#e5534b', '#4caf7d'];

async function loadAgeMap() {
  const box = document.getElementById('agemap');
  if (!box) return;
  box.innerHTML = '<div class="loading">Working out the ages…</div>';
  try { _amData = await api('/api/ages/map'); }
  catch (e) { box.innerHTML = '<div class="loading">' + esc(e.message) + '</div>'; return; }
  renderAgeMap();
}

function amColor(pid) {
  if (AM_COL[pid]) return AM_COL[pid];
  const i = (_amData.paths.findIndex(p => p.id === pid) + AM_SPARE.length) % AM_SPARE.length;
  return AM_SPARE[i];
}

function amRuleText(r) {
  if (!r || r.kind === 'none') return '';
  if (r.kind === 'any') return 'ANY 1 OF ' + r.of;
  if (r.kind === 'min') return r.min + ' OF ' + r.of;
  if (r.kind === 'split') return 'SPLIT';
  return r.of > 1 ? 'ALL ' + r.of : '';
}

function renderAgeMap() {
  const box = document.getElementById('agemap');
  const d = _amData;
  if (!box || !d) return;
  if (d.missing) { box.innerHTML = '<div class="loading">This pack has no quest book yet.</div>'; return; }
  const C = Object.fromEntries(d.chapters.map(c => [c.id, c]));
  const chain = new Set();
  const up = id => { if (chain.has(id)) return; chain.add(id); (C[id] || {needs: []}).needs.forEach(up); };
  if (_amSel && C[_amSel]) up(_amSel);
  const prevMain = c => { let best = null; d.chapters.forEach(o => { if (o.path === c.path && o.row < c.row && (!best || o.row > best.row)) best = o; }); return best; };
  const s = amSvg(d, {lit: _amSel && C[_amSel] ? chain : null});
  box.innerHTML = amPanel(C) +
    (d.chapters.some(c => c.path === 'main' && c.needs.some(id => C[id] && C[id].path === 'main' && prevMain(c) !== C[id])) ? '<div class="am-note am-bad">Red dashed beside the main path: a main chapter that needs one further back, around other main chapters. The main path should run straight; gate it so it does.</div>' : '') +
    amProblems(d) +
    '<div class="am-note">Each pill is a quest chapter, in the age its items and the chapters it needs put it. Every line is a requirement: a chapter opens once its lines in are done. Gold: the chapter opens its age. Badge: how many lines in are needed. ⚠: something to check. Click a chapter for why it sits where it does.' +
    (d.loops.length ? ' <b class="am-bad">' + d.loops.length + ' loop' + (d.loops.length > 1 ? 's' : '') + ' (red dashed): chapters that need each other.</b>' : '') + '</div>' +
    '<div class="am-scroll">' + s + '</div>';
}

// The drawing, shared by the ages map and the chapters map: chapters as pills in lanes (paths, or chapter groups)
// and rows, lines routed by the rules at the top of this file. o: {lit: Set of chapter ids to show (null = all),
// color(pathId), bands (age labels, default true), pick / hover (function names), LX, GAP0, LANE, maxW, fit}
function amSvg(d, o) {
  const C = Object.fromEntries(d.chapters.map(c => [c.id, c]));
  const amColor = o.color || window.amColor, pick = o.pick || 'amPick', bands = o.bands !== false;
  const paths = d.paths.filter(p => p.id === 'main' || d.chapters.some(c => c.path === p.id));
  const laneOf = c => Math.max(0, paths.findIndex(p => p.id === c.path));
  const NODE = 30, FILL0 = 16, SLOT = 10, OFF = 16, HOP = 11, LX = o.LX || 380, GAP0 = o.GAP0 || 230, LANE = o.LANE || 210;
  const X = c => laneOf(c) === 0 ? LX : LX + GAP0 + (laneOf(c) - 1) * LANE;
  const PW = c => Math.min(o.maxW || 196, 48 + c.title.length * 6.8);
  const optional = c => { const p = paths[laneOf(c)]; return !!(p && p.optional); };

  // rows: the server's; an age with no chapter still gets one empty row so it shows
  const rowsOf = [];
  d.chapters.forEach(c => (rowsOf[c.row] = rowsOf[c.row] || []).push(c));
  const ageRows = d.ages.map((a, i) => [...new Set(d.chapters.filter(c => c.age === i).map(c => c.row))].sort((x, y) => x - y));

  // links: one per requirement
  const prevIn = c => { let best = null; d.chapters.forEach(o => { if (laneOf(o) === laneOf(c) && o.row < c.row && (!best || o.row > best.row)) best = o; }); return best; };
  const links = [];
  d.chapters.forEach(q => q.needs.forEach(id => {
    const p = C[id]; if (!p) return;
    const lp = laneOf(p), lq = laneOf(q), loop = q.loops.includes(id);
    let t;
    if (lp === lq && prevIn(q) === p) t = 'run';
    else if (lp === 0 && lq === 0) t = 'bypass';
    else if (lp === 0 && lq > 0) t = q.needs.some(o => C[o] && laneOf(C[o]) === lq) ? 'join' : 'fork';
    else t = 'merge';
    links.push({t, d: p, q, loop, layer: t === 'run' ? 0 : 1});
  }));
  links.filter(L => L.t !== 'run').forEach((L, i) => L.layer = i + 1);

  const inWay = (ln, a, b, L) => d.chapters.some(o => o !== L.d && o !== L.q && laneOf(o) === ln && o.row > a && o.row < b);
  const gutter = (c, towards) => { const ln = laneOf(c); if (ln === 0) return X(c) + GAP0 / 2; const half = ln === 0 || (ln === 1 && towards < X(c)) ? GAP0 / 2 : LANE / 2; return X(c) + (towards > X(c) ? 1 : -1) * half; };

  // exits: per chapter, lines leaving sideways get their own offset; the furthest goes outermost
  const exits = {};
  links.filter(L => L.t !== 'run').forEach(L => (exits[L.d.id] = exits[L.d.id] || []).push(L));
  Object.values(exits).forEach(list => {
    const right = list.filter(L => X(L.q) >= X(L.d)).sort((a, b) => Math.abs(X(a.q) - X(a.d)) - Math.abs(X(b.q) - X(b.d)));
    const left = list.filter(L => X(L.q) < X(L.d)).sort((a, b) => Math.abs(X(a.q) - X(a.d)) - Math.abs(X(b.q) - X(b.d)));
    right.forEach((L, i) => L.o1 = OFF * (i + 1));
    left.forEach((L, i) => L.o1 = -OFF * (i + 1));
  });
  // entries: lines coming in from the side sit beside the chapter's own path line, on the side they come from
  const entries = {};
  links.filter(L => L.t !== 'run').forEach(L => (entries[L.q.id] = entries[L.q.id] || []).push(L));
  Object.values(entries).forEach(list => {
    const right = list.filter(L => X(L.d) + (L.o1 || 0) > X(L.q)).sort((a, b) => X(a.d) - X(b.d));
    const left = list.filter(L => X(L.d) + (L.o1 || 0) <= X(L.q)).sort((a, b) => X(b.d) - X(a.d));
    right.forEach((L, i) => L.o2 = OFF * (i + 1));
    left.forEach((L, i) => L.o2 = -OFF * (i + 1));
  });

  // horizontal pieces live in filler rows (filler f sits just above chapter row f); each gets its own slot
  const segs = {};
  const seg = (f, x1, x2, L, key, out) => (segs[f] = segs[f] || []).push({a: Math.min(x1, x2), b: Math.max(x1, x2), L, key, out});
  const gutN = {};
  const ownGap = gx => { const n = gutN[gx] = (gutN[gx] || 0) + 1; return gx + (n - 1) * 9; };   // each line its own lane in a gap
  links.forEach(L => {
    if (L.t === 'run') return;
    const xd = X(L.d), xq = X(L.q), x1 = xd + (L.o1 || 0), x2 = xq + (L.o2 || 0);
    const srcBlocked = inWay(laneOf(L.d), L.d.row, L.q.row, L), dstBlocked = inWay(laneOf(L.q), L.d.row, L.q.row, L);
    if (L.t === 'bypass') {                // main to main around other main chapters: out right, down beside main, back in
      L.o1 = Math.abs(L.o1 || OFF); L.o2 = Math.abs(L.o2 || OFF);
      L.route = 'gutter'; L.gx = ownGap(X(L.d) + GAP0 / 2); L.f = L.d.row + 1; L.f2 = L.q.row;
      seg(L.f, X(L.d) + L.o1, L.gx, L, 'k', true); seg(L.f2, L.gx, X(L.q) + L.o2, L, 'k2', false);
    } else if (srcBlocked && dstBlocked) {        // both lanes have chapters in the way: down the gap beside the target lane
      L.route = 'gutter'; L.gx = ownGap(gutter(L.q, xd)); L.f = L.d.row + 1; L.f2 = L.q.row;
      seg(L.f, x1, L.gx, L, 'k', true); seg(L.f2, L.gx, x2, L, 'k2', false);
    } else if (srcBlocked || L.t === 'fork' || L.t === 'join') {   // across first, then down the target lane
      L.route = 'early'; L.f = L.d.row + 1; seg(L.f, x1, x2, L, 'k', true);
    } else {                                // down its own lane, then across above the chapter it opens
      L.route = 'late'; L.f = L.q.row; seg(L.f, x1, x2, L, 'k', false);
    }
  });
  Object.values(segs).forEach(list => {
    const used = [];
    list.sort((a, b) => (a.out === b.out ? 0 : a.out ? -1 : 1) || (b.b - b.a) - (a.b - a.a)).forEach(g => {
      let k = 0;
      while (used.some(u => u.k === k && !(u.b + 14 < g.a || u.a - 14 > g.b))) k++;
      g.k = k; used.push(g); g.L[g.key] = k;
    });
  });

  // heights: a chapter with 2+ lines in gets room for its dots; a branch's end bar gets room under it
  const hasOut = new Set(links.map(L => L.d.id));
  const ends = c => laneOf(c) > 0 && !hasOut.has(c.id);
  const many = c => c.needs.length > 1;
  const fillH = f => ((rowsOf[f - 1] || []).some(ends) ? 10 : 0) + FILL0 + (segs[f] || []).reduce((m, g) => Math.max(m, g.k + 1), 0) * SLOT;
  const padTop = f => (rowsOf[f - 1] || []).some(ends) ? 10 : 0;
  const yF = {}, yN = {}, band = [];
  let y = 56;
  d.ages.forEach((a, ai) => {
    band[ai] = {top: y};
    ageRows[ai].forEach(f => {
      const inRow = rowsOf[f] || [];
      yF[f] = y; y += fillH(f) + (inRow.some(many) ? 20 : 0);
      inRow.forEach(c => yN[c.id] = y + NODE / 2); y += NODE;
    });
    if (!ageRows[ai].length) y += NODE + FILL0;
    y += 8; if (y - band[ai].top < 74) y = band[ai].top + 74;
    band[ai].h = y - band[ai].top;
  });
  const fy = (f, k) => yF[f] + padTop(f) + FILL0 / 2 + (k || 0) * SLOT + 4;
  const top = c => yN[c.id] - NODE / 2 - (many(c) ? 16 : 0), bot = c => yN[c.id] + NODE / 2;
  const H = y + 24, W = Math.max((paths.length > 1 ? LX + GAP0 + (paths.length - 2) * LANE : LX) + (o.padR || LANE + 160), o.minW || 900);

  links.forEach(L => {
    const xd = X(L.d), xq = X(L.q), x1 = xd + (L.o1 || 0), x2 = xq + (L.o2 || 0);
    if (L.t === 'run') L.pts = [[xd, bot(L.d)], [xq, top(L.q)]];
    else if (L.route === 'gutter') L.pts = [[x1, bot(L.d)], [x1, fy(L.f, L.k)], [L.gx, fy(L.f, L.k)], [L.gx, fy(L.f2, L.k2)], [x2, fy(L.f2, L.k2)], [x2, top(L.q)]];
    else L.pts = [[x1, bot(L.d)], [x1, fy(L.f, L.k)], [x2, fy(L.f, L.k)], [x2, top(L.q)]];
  });
  // two lines never share a run: a vertical piece on top of another line's is moved aside
  const verts = () => { const v = []; links.forEach(L => { for (let i = 1; i < L.pts.length; i++) { const [a, b] = [L.pts[i - 1], L.pts[i]]; if (a[0] === b[0]) v.push({L, i, x: a[0], y1: Math.min(a[1], b[1]), y2: Math.max(a[1], b[1])}); } }); return v; };
  for (let pass = 0; pass < 4; pass++) {
    let moved = false; const v = verts();
    v.forEach((s, n) => {
      if (s.L.t === 'run' || s.i === 1 || s.i === s.L.pts.length - 1) return;   // ends stay on their chapters
      if (v.some((o, m) => m < n && o.L !== s.L && Math.abs(o.x - s.x) < 6 && o.y1 < s.y2 - 2 && o.y2 > s.y1 + 2)) {
        s.L.pts[s.i - 1][0] += 7; s.L.pts[s.i][0] += 7; moved = true;
      }
    });
    if (!moved) break;
  }

  // drawing, layer by layer: each line bridges over the lines on lower layers that it crosses
  const vs = verts();
  const hops = (L, yy, xa, xb) => vs.filter(v => v.L !== L && v.L.layer < L.layer && v.x > Math.min(xa, xb) + 8 && v.x < Math.max(xa, xb) - 8 && yy > v.y1 + 2 && yy < v.y2 - 2).map(v => v.x);
  const pathD = (L, r = 9) => {
    const p = L.pts; let s = 'M' + p[0][0] + ',' + p[0][1], cur = p[0];
    const lineTo = q => {
      if (cur[1] === q[1] && cur[0] !== q[0]) {
        const dir = q[0] > cur[0] ? 1 : -1;
        const xs = [...new Set(hops(L, cur[1], cur[0], q[0]))].sort((a, b) => dir * (a - b)), groups = [];
        xs.forEach(cx => { const g = groups[groups.length - 1]; if (g && Math.abs(cx - g[g.length - 1]) < 2 * HOP + 10) g.push(cx); else groups.push([cx]); });
        groups.forEach(g => { const a = g[0] - dir * HOP, b = g[g.length - 1] + dir * HOP; s += ' L' + a + ',' + cur[1] + ' A' + (Math.abs(b - a) / 2) + ',' + HOP + ' 0 0 ' + (dir > 0 ? 1 : 0) + ' ' + b + ',' + cur[1]; });
      }
      s += ' L' + q[0] + ',' + q[1]; cur = q;
    };
    for (let i = 1; i < p.length; i++) {
      if (i === p.length - 1) { lineTo(p[i]); break; }
      const [x0, y0] = p[i - 1], [x1, y1] = p[i], [x2, y2] = p[i + 1];
      const l1 = Math.hypot(x1 - x0, y1 - y0) || 1, l2 = Math.hypot(x2 - x1, y2 - y1) || 1, r1 = Math.min(r, l1 / 2, l2 / 2);
      lineTo([x1 - (x1 - x0) / l1 * r1, y1 - (y1 - y0) / l1 * r1]);
      const b = [x1 + (x2 - x1) / l2 * r1, y1 + (y2 - y1) / l2 * r1];
      s += ' Q' + x1 + ',' + y1 + ' ' + b[0] + ',' + b[1]; cur = b;
    }
    return s;
  };

  const chain = o.lit || null;
  const lit = L => !chain || (chain.has(L.d.id) && chain.has(L.q.id));
  const lineCol = L => (L.loop || L.t === 'bypass') ? '#ff5d5d' : L.t === 'merge' ? amColor(L.d.path) : (laneOf(L.q) ? amColor(L.q.path) : amColor(L.d.path));
  const stroke = (dd, c, w, dash, fade) => '<path d="' + dd + '" stroke="' + c + '" stroke-width="' + w + '" fill="none" stroke-linecap="round"' + (dash ? ' stroke-dasharray="' + dash + '"' : '') + (fade ? ' opacity=".12"' : '') + '/>';

  let s = '<svg class="am-svg" ' + (o.fit ? 'viewBox="0 0 ' + W + ' ' + H + '" style="width:100%;max-width:' + W + 'px;height:auto"' : 'width="' + W + '" height="' + H + '"') + '><defs>' +
    d.chapters.filter(c => paths[laneOf(c)] && paths[laneOf(c)].crossover).map(c => {
      const cols = [...new Set(c.needs.map(id => C[id]).filter(o => o && laneOf(o) > 0 && o.path !== c.path).map(o => amColor(o.path)))];
      return cols.length > 1 ? '<linearGradient id="amx_' + c.id + '" x1="0" x2="1">' + cols.map((x, i) => '<stop offset="' + (i / (cols.length - 1)) + '" stop-color="' + x + '"/>').join('') + '</linearGradient>' : '';
    }).join('') + '</defs>';
  if (bands) d.ages.forEach((a, i) => {
    const b = band[i], op = d.chapters.filter(c => c.age === i && c.opener);
    s += '<g class="am-band" onclick="amAge(' + i + ')"><rect x="0" y="' + b.top + '" width="' + W + '" height="' + b.h + '" fill="' + (i % 2 ? 'var(--surface-100)' : 'var(--surface-000)') + '"/>' +
      '<text x="16" y="' + (b.top + 22) + '" class="am-age">' + (i + 1) + '. ' + esc(a.name.length > 30 ? a.name.slice(0, 29) + '…' : a.name) + '<title>' + esc(a.name + (a.meaning ? '\n' + a.meaning : '')) + '</title></text>' +
      '<text x="16" y="' + (b.top + 40) + '" class="am-sub">' + esc((s => s.length > 44 ? s.slice(0, 43) + '…' : s)(op.length ? 'Opened by ' + op.map(o => o.title).join(' or ') : (i ? '⚠ no chapter opens it' : 'Where everyone starts'))) + '</text>' +
      (a.main ? '<text x="16" y="' + (b.top + 56) + '" class="am-sub am-link">open the age ›</text>'
              : '<text x="16" y="' + (b.top + 56) + '" class="am-bad-t">⚠ no main-path chapter: does it earn its place?</text>') + '</g>';
  });
  paths.forEach(p => {
    const x = X({path: p.id, row: 0}) ;
    s += '<rect x="' + (x - 58) + '" y="14" width="116" height="24" rx="12" fill="' + amColor(p.id) + '"' + (p.optional ? ' fill-opacity=".6"' : '') + '/>' +
      '<text x="' + x + '" y="30" text-anchor="middle" class="am-path">' + esc(p.name) + '</text>';
  });
  [...links].sort((a, b) => (lit(a) ? 1 : 0) - (lit(b) ? 1 : 0) || a.layer - b.layer).forEach(L => {
    const dd = pathD(L), c = lineCol(L), fade = !lit(L);
    if (L.t === 'run') s += stroke(dd, c, 7, optional(L.q) ? '12 7' : '', fade);
    else s += stroke(dd, 'var(--surface-000)', 11, '', fade) + stroke(dd, c, L.t === 'bypass' ? 5 : 7, (L.loop || L.t === 'bypass') ? '8 6' : (optional(L.q) ? '12 7' : ''), fade);
    if (L.loop) s += '<title>' + esc(L.q.title + ' and ' + L.d.title + ' need each other: a loop') + '</title>';
  });
  // a dot where each line meets a chapter with 2+ lines in: solid = needed, ring = one of several will do
  links.filter(L => many(L.q)).forEach(L => {
    const [ex, ey] = L.pts[L.pts.length - 1], c = lineCol(L), req = !['any', 'min'].includes(L.q.rule.kind), fade = !lit(L);
    s += '<line x1="' + ex + '" y1="' + ey + '" x2="' + ex + '" y2="' + (ey + 7) + '" stroke="' + c + '" stroke-width="7"' + (fade ? ' opacity=".12"' : '') + '/>' +
      '<circle cx="' + ex + '" cy="' + (ey + 7) + '" r="5.5" fill="' + (req ? c : 'var(--surface-000)') + '" stroke="' + c + '" stroke-width="2.5"' + (fade ? ' opacity=".12"' : '') + '><title>' +
      esc(L.q.title + (req ? ' needs ' : ' can open from ') + L.d.title) + '</title></circle>';
  });
  d.chapters.forEach(c => {
    const x = X(c), w = PW(c), y0 = yN[c.id] - NODE / 2, col = amColor(c.path), p = paths[laneOf(c)] || {};
    const cross = p.crossover ? (c.needs.map(id => C[id]).filter(o => o && laneOf(o) > 0 && o.path !== c.path).map(o => o.path)) : [];
    const strokeC = c.opener ? '#d9a441' : (cross.length > 1 ? 'url(#amx_' + c.id + ')' : col);
    const warn = c.flag || c.unreachable.length || c.suggest.length || c.loops.length || c.early.length || c.untaught.length || c.repeats.length;
    const dup = c.dupes.length > 0;
    const fade = chain && !chain.has(c.id);
    if (ends(c)) s += '<line x1="' + (x - 16) + '" y1="' + (bot(c) + 7) + '" x2="' + (x + 16) + '" y2="' + (bot(c) + 7) + '" stroke="' + col + '" stroke-width="6" stroke-linecap="round"' + (fade ? ' opacity=".2"' : '') + '><title>' + esc(p.name || 'Path') + ' ends here</title></line>';
    s += '<g class="am-pill' + (fade ? ' am-fade' : '') + '" data-id="' + c.id + '" onclick="' + pick + '(\'' + c.id + '\')"' + (o.hover ? ' onmouseenter="' + o.hover + '(\'' + c.id + '\')" onmouseleave="' + o.hover + '(null)"' : '') + '><title>' + esc(c.tip || (c.title + ' (' + c.quests + ' quests)')) + '</title>' +
      '<rect x="' + (x - w / 2) + '" y="' + y0 + '" width="' + w + '" height="' + NODE + '" rx="15" fill="var(--surface-000)" stroke="' + (dup || c.flag ? '#ff5d5d' : strokeC) + '" stroke-width="' + (c.opener ? 4 : 3) + '"' + (p.optional || c.flag ? ' stroke-dasharray="6 4"' : '') + '/>' +
      (amIcon(c) ? '<image href="' + amIcon(c) + '" x="' + (x - w / 2 + 9) + '" y="' + (y0 + 7) + '" width="16" height="16" style="image-rendering:pixelated"/>' : '') +
      '<text x="' + (x - w / 2 + 31) + '" y="' + (y0 + 19) + '" class="am-title' + (c.opener ? ' am-open' : '') + (p.optional ? ' am-opt' : '') + '">' + esc(c.title) + '</text>' +
      (warn ? '<text x="' + (x + w / 2 + 6) + '" y="' + (y0 + 19) + '" class="am-warn">⚠</text>' : '') +
      (dup ? '<text x="' + (x + w / 2 + (warn ? 22 : 6)) + '" y="' + (y0 + 19) + '" class="am-bad-t">DUPLICATE</text>' : '') + '</g>';
    const rt = amRuleText(c.rule);
    if (rt && many(c)) { const bw = rt.length * 6 + 12, bx = x - w / 2 - bw - 6; s += '<rect x="' + bx + '" y="' + (y0 + 8) + '" width="' + bw + '" height="14" rx="7" fill="var(--ink)"/><text x="' + (bx + bw / 2) + '" y="' + (y0 + 18) + '" text-anchor="middle" class="am-badge">' + rt + '</text>'; }
  });
  s += '</svg>';
  if (bands) { window._amLinks = links; window._amPills = d.chapters.map(c => ({id: c.id, x: X(c) - PW(c) / 2, y: yN[c.id] - NODE / 2, w: PW(c), h: NODE})); }
  return s;
}

function amProblems(d) {
  const n = k => d.chapters.reduce((t, c) => t + c[k].length, 0);
  const dup = d.chapters.filter(c => c.dupes.length).length, rep = n('repeats'), un = n('untaught'), early = n('early');
  const bare = d.ages.filter(a => !a.main).length;
  const parts = [dup && dup + ' duplicate chapter' + (dup > 1 ? 's' : ''), rep && rep + ' repeated quest' + (rep > 1 ? 's' : ''),
    un && un + ' quest' + (un > 1 ? 's' : '') + ' assigned before taught', early && early + ' asked for too early',
    bare && bare + ' age' + (bare > 1 ? 's' : '') + ' with no main-path chapter'].filter(Boolean);
  return parts.length ? '<div class="am-note am-bad">To clean up: ' + parts.join(' · ') + '. Click a chapter marked ⚠ or DUPLICATE for the details.</div>' : '';
}

function amPanel(C) {
  if (!_amSel || !C[_amSel]) return '';
  const c = C[_amSel], a = _amData.ages[c.age] || {}, rt = amRuleText(c.rule);
  const steps = [];
  const seen = new Set(); const walk = id => { if (seen.has(id)) return; seen.add(id); (C[id] || {needs: []}).needs.forEach(walk); if (id !== c.id) steps.push(C[id]); };
  walk(c.id);
  const names = ids => ids.map(id => C[id] ? '<a onclick="amPick(\'' + id + '\')">' + esc(C[id].title) + '</a>' : esc(id)).join(', ');
  return '<div class="am-panel" style="border-left-color:' + amColor(c.path) + '">' +
    '<div><b>' + esc(c.title) + '</b> <span class="am-sub">' + esc((_amData.paths.find(p => p.id === c.path) || {}).name || c.path) + ' · ' + esc(a.name || '') + ' · ' + c.quests + ' quests</span> ' +
    '<button class="btn-sm" onclick="openChapterPage(\'' + c.id + '\')">Open the chapter page</button> <button class="btn-sm" onclick="amPick(null)">Clear</button></div>' +
    '<div>Sits in <b>' + esc(a.name || '') + '</b> because ' + (c.why === 'needs' ? 'a chapter it needs is there' : (c.driver_name ? 'it asks for <b>' + esc(c.driver_name) + '</b>' : 'nothing it asks for needs more')) + '.</div>' +
    '<div>Opens when done: ' + (c.needs.length ? names(c.needs) + (rt ? ' <span class="am-sub">(' + esc(rt) + ')</span>' : '') : 'nothing, it is where you start') + '</div>' +
    (c.rule.kind === 'split' ? '<div class="am-warn-t">⚠ Its lines in sit on ' + c.rule.quests + ' different quests, so each opens part of the chapter on its own.</div>' : '') +
    (c.suggest.length ? '<div class="am-warn-t">⚠ It asks for ' + esc(c.driver_name || 'an item') + ', but nothing makes the player finish ' + names(c.suggest) + ' first. Link it off that chapter.</div>' : '') +
    (c.dupes.length ? '<div class="am-bad-t2">✖ Duplicate of ' + names(c.dupes) + ': same title or mostly the same items. Keep one.</div>' : '') +
    (c.repeats.length ? '<div class="am-warn-t">⚠ ' + c.repeats.length + ' quest' + (c.repeats.length > 1 ? 's' : '') + ' ask for exactly what a quest in another chapter does: ' + c.repeats.slice(0, 6).map(e => esc(e.names.join(' + ')) + ' (also in ' + names(e.also) + ')').join('; ') + (c.repeats.length > 6 ? '; …' : '') + '</div>' : '') +
    (c.untaught.length ? '<div class="am-warn-t">⚠ Assigned before it is taught: ' + c.untaught.slice(0, 8).map(e => '<a onclick="goItem(\'' + e.item + '\')">' + esc(e.name) + '</a> needs ' + esc(e.station_names.map((n, k) => n + (e.others[k] ? ' (or ' + e.others[k] + ' like it)' : '')).join(' and ')) + ', which no earlier quest shows').join('; ') + (c.untaught.length > 8 ? '; and ' + (c.untaught.length - 8) + ' more' : '') + '.</div>' : '') +
    (c.early.length ? '<div class="am-warn-t">⚠ Asked for before anyone shows the player how: ' + c.early.map(e => '<a onclick="goItem(\'' + e.item + '\')">' + esc(e.name) + '</a> needs ' + esc(e.gate_name) + (e.teachers.length ? ', taught in ' + names(e.teachers) : ', which no chapter teaches')).join('; ') + '. Link this chapter off one of those, or move the quest.</div>' : '') +
    (c.unreachable.length ? '<div class="am-warn-t">⚠ Pack Forge can\'t trace how to make these yet (no recipe it can follow in the capture). Check them, or say how on the <a onclick="location.hash=\'map\'">Mapping</a> page: ' + c.unreachable.map(u => '<a onclick="goItem(\'' + u.item + '\')">' + esc(u.name) + '</a>').join(', ') + '</div>' : '') +
    (c.loops.length ? '<div class="am-warn-t">⚠ Loop: it needs ' + names(c.loops) + ', which needs it back.</div>' : '') +
    (c.quest_list && c.quest_list.length ? '<details><summary>Its ' + c.quest_list.length + ' quests</summary><div class="am-quests">' + [...c.quest_list].sort((a, b) => a.title.localeCompare(b.title)).map(x => '<a onclick="openQuestPage(\'' + x.id + '\')">' + esc(x.title) + '</a>').join('') + '</div></details>' : '') +
    (steps.length ? '<div class="am-sub">The whole way there: ' + steps.map(o => '<span style="color:' + amColor(o.path) + '">' + esc(o.title) + '</span>').join(' → ') + '</div>' : '') +
    '</div>';
}

function amIcon(c) { const i = c.icon || {}; return i.item ? _texUrl(i.item) : (i.image ? _packAsset(i.image) : null); }
function amPick(id) { _amSel = _amSel === id ? null : id; renderAgeMap(); }
function amAge(i) { ageView('openers'); setTimeout(() => { const el = document.querySelectorAll('#board-columns .board-col')[i]; if (el) el.scrollIntoView({behavior: 'smooth', inline: 'start', block: 'nearest'}); }, 50); }
