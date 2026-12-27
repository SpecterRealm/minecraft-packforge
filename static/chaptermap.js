// The chapters map: how the chapters open each other. One band per chapter group, top to bottom in play order;
// inside a band the chapters sit in as many rows as they need, a chapter always below the ones it needs.
//
// cmLayout works out the whole picture from the data and a width, touches no page, and always gives the same picture
// for the same input (its shuffling is seeded). cmSvg turns that into the drawing. chapterpage.js puts it on the page.
//
// Drawing rules:
//  - all lines out of one chapter leave as one trunk, which forks where they part
//  - lines run sideways only between rows, and pass a row only through a gap between boxes, never under one
//  - left to right, chapters and gaps are ordered so that few lines cross
//  - unless all links are asked for, a link that a longer path already covers is left out
'use strict';

// V: raise it when the layout changes, so pictures kept in the browser are worked out again
const CM = {V: 1, LABEL: 128, PAD: 12, BOX: 34, SEP: 16, LANE: 13, TRACK: 11, PORT: 14};

/* ---------- which links to draw ---------- */
// Returns {ids, groups, links: [{from, to, lines, back, two, covered}], drawn(all)}. `back` links are the ones left out
// to make the chapters a plain one-way order; `covered` ones say nothing a chain of other links does not say.
function cmGraph(m) {
  const at = new Map(m.chapters.map((c, i) => [c.id, i]));
  const seen = new Set();
  const links = m.links.filter(l => {
    const k = l.from + ' ' + l.to;
    return l.from !== l.to && at.has(l.from) && at.has(l.to) && !seen.has(k) && seen.add(k);
  }).map(l => ({from: l.from, to: l.to, lines: l.lines || [], back: false, covered: false}));
  links.forEach(l => l.two = seen.has(l.to + ' ' + l.from));

  const reach = (id, use) => {
    const got = new Set(), todo = [id];
    while (todo.length) { const x = todo.pop(); links.forEach(l => { if (l.from === x && use(l) && !got.has(l.to)) { got.add(l.to); todo.push(l.to); } }); }
    return got;
  };
  // break every loop with as few links as we can: each time, the one whose loss frees the most chapters
  const looped = skip => {
    const r = {}; m.chapters.forEach(c => r[c.id] = reach(c.id, l => !l.back && l !== skip));
    return {n: m.chapters.filter(c => r[c.id].has(c.id)).length, r};
  };
  for (let now = looped(null); now.n; now = looped(null)) {
    const pick = links.filter(l => !l.back && now.r[l.to].has(l.from)).map(l => ({l, n: looped(l).n}))
      .sort((a, b) => a.n - b.n || b.l.two - a.l.two || (at.get(a.l.to) - at.get(a.l.from)) - (at.get(b.l.to) - at.get(b.l.from)))[0];
    pick.l.back = true;
  }
  const down = {}; m.chapters.forEach(c => down[c.id] = reach(c.id, l => !l.back));
  links.forEach(l => { l.covered = !l.back && !l.two && links.some(k => k !== l && !k.back && k.from === l.from && down[k.to].has(l.to)); });

  const known = (m.groups || []).map(g => ({id: g.id, title: g.title}));
  m.chapters.forEach(c => { if (!known.some(g => g.id === c.group_id)) known.push({id: c.group_id, title: c.group || 'No group'}); });
  const linked = new Set(links.flatMap(l => [l.from, l.to]));
  const groups = known.map(g => ({...g, n: m.chapters.filter(c => c.group_id === g.id).length, chapters: m.chapters.filter(c => c.group_id === g.id && linked.has(c.id))})).filter(g => g.chapters.length);
  // a pair that needs each other is one line, drawn the way that is not `back`
  return {groups, links, loose: m.chapters.filter(c => !linked.has(c.id)),
    drawn: all => links.filter(l => !(l.two && l.back) && (all || !l.covered))};
}

function cmBoxWidth(title) { return Math.max(104, Math.min(196, Math.round(50 + title.length * 6.9))); }

/* ---------- where everything goes ---------- */
// Positions as near as they can be to `want` while keeping their order and their distances, inside [lo, hi]
function cmPlace(want, weight, gap, lo, hi) {
  const off = [0]; for (let i = 1; i < want.length; i++) off[i] = off[i - 1] + gap[i];
  const blocks = [];
  want.forEach((x, i) => {
    blocks.push({s: (x - off[i]) * weight[i], w: weight[i], n: 1});
    while (blocks.length > 1) {
      const b = blocks[blocks.length - 1], a = blocks[blocks.length - 2];
      if (a.s / a.w <= b.s / b.w) break;
      a.s += b.s; a.w += b.w; a.n += b.n; blocks.pop();
    }
  });
  const top = Math.max(lo, hi - off[off.length - 1]), out = [];
  blocks.forEach(b => { for (let k = 0; k < b.n; k++) out.push(Math.max(lo, Math.min(top, b.s / b.w)) + off[out.length]); });
  return out;
}

function cmLayout(m, o) {
  const all = !!(o && o.all), g = cmGraph(m), edges = g.drawn(all);
  const W0 = Math.max(560, Math.round((o && o.width) || 936));
  if (!edges.length) return {W: W0, H: 0, bands: [], boxes: [], lines: [], links: g.links};
  let seed = 7; const rnd = n => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return Math.floor(seed / 0x80000000 * n); };
  const box = {}; g.groups.forEach((gr, b) => gr.chapters.forEach(c => box[c.id] = {id: c.id, c, band: b, w: cmBoxWidth(c.title)}));
  const widest = Math.max(...Object.values(box).map(b => b.w));
  const L = CM.LABEL + CM.PAD;
  let R = Math.max(W0, L + widest + CM.PAD) - CM.PAD;

  // inside a band, who must sit above whom
  const above = {}, below = {};
  Object.keys(box).forEach(id => { above[id] = []; below[id] = []; });
  g.links.forEach(l => { if (box[l.from].band === box[l.to].band) { const [a, b] = l.back ? [l.to, l.from] : [l.from, l.to]; above[b].push(a); below[a].push(b); } });
  const tall = {}, height = id => tall[id] || (tall[id] = 1 + Math.max(0, ...below[id].map(height)));

  const half = it => it.w / 2, sep = (a, b) => (a.w + b.w) / 2 + (a.id && b.id ? CM.SEP : a.id || b.id ? 9 : 0);
  const rowWidth = row => { let t = 0; for (let i = 0; i < row.length; i++) t += i ? sep(row[i - 1], row[i]) : row[i].w / 2; return row.length ? t + row[row.length - 1].w / 2 : 0; };

  // deal each band's chapters into rows; `extra` rows for bands that turned out too full
  const deal = extra => {
    let r0 = 0; const rowOf = {}, bandRows = [];
    g.groups.forEach((gr, b) => {
      let room = (R - L) * .8; const need = gr.chapters.reduce((t, c) => t + box[c.id].w + CM.SEP, 0);
      if (extra[b]) room = Math.min(room, Math.max(widest, need / (Math.ceil(need / room) + extra[b]) * 1.1));
      const left = [...gr.chapters].sort((x, y) => height(y.id) - height(x.id)); let r = r0;
      while (left.length) {
        let used = 0;
        const take = left.filter(c => above[c.id].every(a => rowOf[a] !== undefined && rowOf[a] < r) && (used === 0 || used + box[c.id].w <= room) && (used += box[c.id].w + CM.SEP));
        take.forEach(c => { rowOf[c.id] = r; left.splice(left.indexOf(c), 1); }); r++;
      }
      bandRows.push([r0, r]); r0 = r;
    });
    return {rowOf, bandRows, n: r0};
  };

  // one net per source chapter (its trunk); a two-way link, or one that runs up the map, is a net of its own, which
  // leaves its chapter beside the trunk
  const build = (st, keep) => {
    const nets = new Map(), rows = Array.from({length: st.n}, () => []), gaps = Array.from({length: st.n}, () => []), item = {};
    Object.values(box).forEach(b => rows[st.rowOf[b.id]].push(item[b.id] = {id: b.id, key: b.id, w: b.w, r: st.rowOf[b.id]}));
    edges.forEach(e => {
      const up = st.rowOf[e.from] > st.rowOf[e.to], a = up ? e.to : e.from, z = up ? e.from : e.to;
      const own = up || e.two, key = own ? 'own ' + e.from + ' ' + e.to : e.from;
      if (!nets.has(key)) nets.set(key, {key, up, src: e.from, top: a, ends: [], side: own ? CM.PORT * (1 + [...nets.values()].filter(n => n.side && n.top === a).length) : 0});
      nets.get(key).ends.push({id: z, e});
    });
    nets.forEach(n => {
      const r1 = st.rowOf[n.top], last = Math.max(...n.ends.map(x => st.rowOf[x.id])); let from = item[n.top];
      n.chain = [from];
      for (let r = r1 + 1; r <= last; r++) {
        n.ends.forEach(x => { if (st.rowOf[x.id] === r) gaps[r - 1].push({n, a: from, b: item[x.id], x}); });
        if (r < last) { const d = {id: null, key: n.key + '|' + r, net: n, w: CM.LANE, r}; rows[r].push(d); gaps[r - 1].push({n, a: from, b: d}); n.chain.push(from = d); }
      }
    });
    if (keep) rows.forEach(row => { row.forEach(it => it.o = keep.has(it.key) ? keep.get(it.key) : 0.5); row.sort((a, b) => a.o - b.o); });
    rows.forEach(spread);
    return {st, rows, gaps, nets, item};
  };
  // a quick guess at positions, for scoring an order
  const spread = row => {
    const n = row.length, spare = R - L - rowWidth(row), slack = spare > 0 ? spare / (n + 1) : 0; let x = L;
    for (let i = 0; i < n; i++) { const it = row[i]; x += slack + (i ? sep(row[i - 1], it) : it.w / 2); it.p = i; it.x = x; }
    row.over = spare < 0 ? -spare : 0;
  };
  const AP = new Int32Array(edges.length * 2), BP = new Int32Array(edges.length * 2);
  const gapCost = gap => {
    const n = gap.length; let c = 0, run = 0;
    for (let i = 0; i < n; i++) {
      const s = gap[i], a = AP[i] = s.a.p, b = BP[i] = s.b.p, d = s.a.x - s.b.x;
      run += (d < 0 ? -d : d) * (s.a.id || s.b.id ? 1 : 1.6);
      for (let j = 0; j < i; j++) if ((a - AP[j]) * (b - BP[j]) < 0) c++;
    }
    return c + run / 260;
  };
  const rowCost = row => row.over * .2;
  const around = (P, r) => (r ? gapCost(P.gaps[r - 1]) : 0) + gapCost(P.gaps[r]) + rowCost(P.rows[r]);
  const cost = P => P.gaps.reduce((t, x) => t + gapCost(x), 0) + P.rows.reduce((t, x) => t + rowCost(x), 0);
  const orderOf = P => { const k = new Map(); P.rows.forEach(row => row.forEach((it, i) => k.set(it.key, (i + .5) / row.length))); return k; };

  // cool down from loose to strict: move things within a row, now and then a chapter to another row of its band
  const search = (P, steps, hot) => {
    let now = cost(P), best = now, bestP = {rowOf: {...P.st.rowOf}, k: orderOf(P)};
    for (let i = 0; i < steps; i++) {
      const T = hot * Math.pow(.02, i / steps);
      const ok = d => d <= 0 || rnd(1e6) / 1e6 < Math.exp(-d / T);
      if (i % 20 === 0) {
        const ids = Object.keys(box), id = ids[rnd(ids.length)], [a, z] = P.st.bandRows[box[id].band], r = a + rnd(z - a), was = P.st.rowOf[id];
        if (r === was || above[id].some(x => P.st.rowOf[x] >= r) || below[id].some(x => P.st.rowOf[x] <= r)) continue;
        if (P.rows[was].filter(it => it.id).length === 1) continue;
        const k = orderOf(P); k.set(id, rnd(1000) / 1000);
        const Q = build({...P.st, rowOf: {...P.st.rowOf, [id]: r}}, k), c = cost(Q);
        if (ok(c - now)) { P = Q; now = c; }
      } else if (i % 8 === 1) {
        // a stretch of one trunk moves over in all its rows at once
        const long = P.long || (P.long = [...P.nets.values()].filter(n => n.chain.length > 2)); if (!long.length) continue;
        const ch = long[rnd(long.length)].chain, f = 1 + rnd(ch.length - 1), t = f + rnd(ch.length - f), to = L + rnd(R - L);
        const r0 = ch[f].r, r1 = ch[t].r, span = () => { let c = 0; for (let r = r0 - 1; r <= r1; r++) c += gapCost(P.gaps[r]) + (r >= r0 ? rowCost(P.rows[r]) : 0); return c; };
        const was = span(), old = [];
        for (let k = f; k <= t; k++) {
          const row = P.rows[ch[k].r]; old.push(row.slice());
          const rest = row.filter(it => it !== ch[k]); let at = rest.findIndex(it => it.x > to); if (at < 0) at = rest.length;
          rest.splice(at, 0, ch[k]); for (let q = 0; q < row.length; q++) row[q] = rest[q];
          spread(row);
        }
        const d = span() - was;
        if (ok(d)) now += d; else old.forEach((o, k) => { const row = P.rows[ch[f + k].r]; for (let q = 0; q < row.length; q++) row[q] = o[q]; spread(row); });
      } else {
        const r = rnd(P.rows.length), row = P.rows[r]; if (row.length < 2) continue;
        const f = rnd(row.length); let t = i % 3 ? f + (rnd(2) ? 1 : -1) : rnd(row.length);
        if (t < 0 || t >= row.length || t === f) continue;
        const was = around(P, r), move = (x, y) => { const it = row[x], d = y > x ? 1 : -1; for (let q = x; q !== y; q += d) row[q] = row[q + d]; row[y] = it; spread(row); };
        move(f, t); const d = around(P, r) - was;
        if (ok(d)) now += d; else move(t, f);
      }
      if (now < best - 1e-6) { best = now; bestP = {rowOf: {...P.st.rowOf}, k: orderOf(P)}; }
    }
    return build({...P.st, rowOf: bestP.rowOf}, bestP.k);
  };

  // real positions: pull each row toward the rows above and below it, straight trunks first
  const settle = P => {
    const nb = new Map(); P.rows.forEach(row => row.forEach(it => nb.set(it, [])));
    P.gaps.forEach(gap => gap.forEach(s => { const w = !s.a.id && !s.b.id ? 8 : !s.b.id ? 3 : 1; nb.get(s.a).push([s.b, w]); nb.get(s.b).push([s.a, w]); }));
    const mid = v => { v.sort((a, b) => a[0] - b[0]); const h = v.reduce((t, x) => t + x[1], 0) / 2; let t = 0; for (const [x, w] of v) { t += w; if (t >= h) return x; } return v[v.length - 1][0]; };
    for (let k = 0; k < 14; k++) {
      const rs = P.rows.map((_, i) => i); if (k % 2) rs.reverse();
      rs.forEach(r => {
        const row = P.rows[r]; if (!row.length) return;
        const want = row.map(it => { const v = nb.get(it).filter(([x]) => k > 7 || (k % 2 ? x.r > r : x.r < r)).map(([x, w]) => [x.x, w]); return v.length ? mid(v) : it.x; });
        cmPlace(want, row.map(it => it.id ? 1 : 3), row.map((it, i) => i ? sep(row[i - 1], it) : 0), L + half(row[0]), R - half(row[row.length - 1])).forEach((x, i) => row[i].x = Math.round(x));
      });
    }
    // take the kinks out: hold as many rows of a trunk as have a clear column in common to one x
    const room = it => { const row = P.rows[it.r], i = row.indexOf(it), a = row[i - 1], b = row[i + 1]; return [a ? a.x + sep(a, it) : L + half(it), b ? b.x - sep(it, b) : R - half(it)]; };
    for (let k = 0; k < 3; k++) P.nets.forEach(n => {
      for (let i = 0; i < n.chain.length;) {
        let lo = -Infinity, hi = Infinity, j = i;
        for (; j < n.chain.length; j++) { const [a, b] = n.chain[j].id ? [n.chain[j].x + n.side, n.chain[j].x + n.side] : room(n.chain[j]); if (Math.max(lo, a) > Math.min(hi, b)) break; lo = Math.max(lo, a); hi = Math.min(hi, b); }
        if (j === i) { i++; continue; }
        const run = n.chain.slice(i, j), after = j === n.chain.length ? n.ends.filter(x => P.st.rowOf[x.id] > n.chain[j - 1].r).map(x => P.item[x.id].x) : [n.chain[j].x];
        const aim = [...run.map(it => it.x), ...after].sort((a, b) => a - b), x = Math.max(lo, Math.min(hi, after.length === 1 && after[0] >= lo && after[0] <= hi ? after[0] : aim[aim.length >> 1]));
        run.forEach(it => { if (!it.id) it.x = Math.round(x); });
        i = j;
      }
    });
  };

  // between two rows: where each line enters its chapter, and which track its sideways run takes
  const tracks = P => {
    let cross = 0, clash = 0, run = 0, kinks = 0;
    P.route = P.gaps.map(gap => {
      const nets = new Map(), into = new Map();
      gap.forEach(s => {
        const k = s.n.key;
        if (!nets.has(k)) nets.set(k, {n: s.n, a: s.a.x + (s.a.id ? s.n.side : 0), ends: []});
        const N = nets.get(k), end = {s, x: s.b.x}; N.ends.push(end);
        if (s.b.id) (into.get(s.b) || into.set(s.b, []).get(s.b)).push({end, a: N.a});
      });
      into.forEach((list, b) => {
        list.sort((p, q) => p.a - q.a);
        const lim = Math.max(half(b) - 14, (list.length - 1) * CM.PORT / 2);
        const want = list.map((p, i) => Math.abs(p.a - b.x) <= lim ? p.a : b.x + (i - (list.length - 1) / 2) * CM.PORT);
        cmPlace(want, list.map(() => 1), list.map(() => Math.min(CM.PORT, 2 * lim / Math.max(1, list.length - 1))), b.x - lim, b.x + lim).forEach((x, i) => list[i].end.x = Math.round(x));
      });
      const N = [...nets.values()];
      // a line's way in must not sit under another line's way out
      N.forEach(A => A.ends.forEach(e => { if (e.s.b.id && N.some(B => B !== A && Math.abs(B.a - e.x) < 5 && B.a !== e.x) || e.s.b.id && N.some(B => B !== A && B.a === e.x)) { const t = into.get(e.s.b); if (t.length === 1) e.x += e.x > e.s.b.x ? -7 : 7; } }));
      const bent = N.filter(A => A.ends.some(e => e.x !== A.a)), flat = N.filter(A => !bent.includes(A));
      bent.forEach(A => { const xs = [A.a, ...A.ends.map(e => e.x)]; A.lo = Math.min(...xs); A.hi = Math.max(...xs); run += A.hi - A.lo; });
      bent.forEach(A => { if (!A.ends.some(e => e.x === A.a)) kinks++; });
      bent.forEach(A => flat.forEach(B => { if (B.a > A.lo && B.a < A.hi) cross++; }));
      const inside = (x, A) => x > A.lo && x < A.hi;
      // the price of A's run lying above B's
      const price = (A, B) => (inside(B.a, A) ? 1 : 0) + A.ends.filter(e => inside(e.x, B)).length + (A.ends.some(e => Math.abs(e.x - B.a) < 5) ? 20 : 0);
      bent.sort((A, B) => A.lo - B.lo || A.hi - B.hi);
      const pr = new Map(bent.map(A => [A, new Map(bent.map(B => [B, A === B ? 0 : price(A, B)]))]));
      for (let better = true, k = 0; better && k < 30; k++) {
        better = false;
        for (let i = 0; i < bent.length; i++) {
          let d = 0, bd = 0, bj = i;
          for (let j = i - 1; j >= 0; j--) { d += pr.get(bent[i]).get(bent[j]) - pr.get(bent[j]).get(bent[i]); if (d < bd) { bd = d; bj = j; } }
          d = 0; for (let j = i + 1; j < bent.length; j++) { d += pr.get(bent[j]).get(bent[i]) - pr.get(bent[i]).get(bent[j]); if (d < bd) { bd = d; bj = j; } }
          if (bj !== i) { bent.splice(bj, 0, bent.splice(i, 1)[0]); better = true; }
        }
      }
      let n = 0;
      bent.forEach((A, i) => {
        A.k = 0;
        for (let j = 0; j < i; j++) { const B = bent[j], c = pr.get(B).get(A); clash += c >= 20 ? 1 : 0; cross += c % 20; if (B.hi + 10 > A.lo && B.lo - 10 < A.hi) A.k = Math.max(A.k, B.k + 1); }
        n = Math.max(n, A.k + 1);
      });
      return {nets, n};
    });
    P.stats = {cross, clash, run, kinks};
    return cross * 10 + kinks * 3 + clash * 200 + run / 60 + P.route.reduce((t, x) => t + x.n, 0) * .7 + P.rows.reduce((t, x) => t + x.over, 0) * 5;
  };
  const full = P => { settle(P); return tracks(P); };

  // try a few starts, keep the best real drawing, then polish it by the real score
  let P = null, score = Infinity;
  const extra = g.groups.map(() => 0);
  for (let tries = 0; tries < 6; tries++) {
    P = null; score = Infinity;
    for (let s = 0; s < 2; s++) { const Q = search(build(deal(extra)), 120000, 4), c = full(Q); if (c < score) { P = Q; score = c; } }
    const full2 = P.rows.map((row, r) => row.over > 0 ? r : -1).filter(r => r >= 0);
    if (!full2.length) break;
    if (tries === 4) { R += Math.ceil(Math.max(...P.rows.map(r => r.over))) + 1; continue; }     // too narrow for one box and its lines: grow
    g.groups.forEach((_, b) => { const [a, z] = P.st.bandRows[b]; if (full2.some(r => r >= a && r < z)) extra[b]++; });
  }
  for (let i = 0, k = 0; i < 900; i++) {
    const Q0 = orderOf(P), st = {...P.st, rowOf: P.st.rowOf}; let rowOf = st.rowOf;
    if (i % 5 === 0) {
      const ids = Object.keys(box), id = ids[k++ % ids.length], [a, z] = st.bandRows[box[id].band], r = a + rnd(z - a);
      if (r === rowOf[id] || above[id].some(x => rowOf[x] >= r) || below[id].some(x => rowOf[x] <= r) || P.rows[rowOf[id]].filter(it => it.id).length === 1) continue;
      rowOf = {...rowOf, [id]: r}; Q0.set(id, rnd(1000) / 1000);
    } else {
      const row = P.rows[rnd(P.rows.length)]; if (row.length < 2) continue;
      const f = rnd(row.length), t = i % 2 ? rnd(row.length) : Math.min(row.length - 1, f + 1); if (f === t) continue;
      Q0.set(row[f].key, (t + (t > f ? 1.01 : -.01)) / row.length);
    }
    const Q = build({...st, rowOf}, Q0), c = full(Q);
    if (c < score - 1e-9) { P = Q; score = c; }
  }

  // heights, then the finished shapes
  const boxes = [], bands = [], lines = [], yTop = [], gapY = [];
  let y = 0;
  g.groups.forEach((gr, b) => {
    const [a, z] = P.st.bandRows[b], band = {id: gr.id, title: gr.title, n: gr.n, y};
    if (!b) y += 14;
    for (let r = a; r < z; r++) {
      if (r) { gapY[r - 1] = y + (r === a ? 12 : 10); y = gapY[r - 1] + Math.max(0, P.route[r - 1].n - 1) * CM.TRACK + 20; }
      yTop[r] = y; y += CM.BOX;
    }
    y += 12; band.h = y - band.y; bands.push(band); band.rowY = yTop[a];
  });
  P.rows.forEach((row, r) => row.forEach(it => { if (it.id) boxes.push({id: it.id, x: Math.round(it.x - half(it)), y: yTop[r], w: it.w, h: CM.BOX, row: r, c: box[it.id].c}); }));
  P.nets.forEach(n => {
    n.ends.forEach(x => {
      const pts = [], end = P.st.rowOf[x.id]; let r = P.st.rowOf[n.top];
      for (; r < end; r++) {
        const N = P.route[r].nets.get(n.key), ty = gapY[r] + (N.k || 0) * CM.TRACK;
        const hit = N.ends.find(e => r + 1 === end ? e.s.x === x : !e.s.b.id);
        if (r === P.st.rowOf[n.top]) pts.push([N.a, yTop[r] + CM.BOX]);
        if (hit.x !== N.a) pts.push([N.a, ty], [hit.x, ty]);
        if (r + 1 === end) pts.push([hit.x, yTop[end]]);
      }
      if (n.up) pts.reverse();
      lines.push({from: x.e.from, to: x.e.to, src: n.src, net: n.key, two: x.e.two, up: n.up, covered: x.e.covered, link: x.e, pts});
    });
  });
  return {W: R + CM.PAD, H: y, bands, boxes, lines, links: g.links, stats: {...P.stats, score}};
}

/* ---------- the drawing ---------- */
// o: {color(group id), pick, hover, hoverGroup (function names)}
function cmSvg(l, o) {
  const name = Object.fromEntries(l.boxes.map(b => [b.id, b.c.title])), list = a => a.map(x => name[x]).join(', ');
  const col = Object.fromEntries(l.boxes.map(b => [b.id, o.color(b.c.group_id)]));
  let s = '<svg class="cmap" width="' + l.W + '" height="' + l.H + '" viewBox="0 0 ' + l.W + ' ' + l.H + '">';
  l.bands.forEach((b, i) => {
    const words = b.title.split(' '), rows = [''];
    words.forEach(w => { const k = rows.length - 1; if (rows[k] && (rows[k] + ' ' + w).length > 13) rows.push(w); else rows[k] = (rows[k] + ' ' + w).trim(); });
    s += '<rect class="cmap-band' + (i % 2 ? ' odd' : '') + '" x="0" y="' + b.y + '" width="' + l.W + '" height="' + b.h + '"/><rect x="0" y="' + b.y + '" width="4" height="' + b.h + '" fill="' + o.color(b.id) + '"/>' +
      '<g class="cmap-group" onmouseenter="' + o.hoverGroup + '(\'' + esc(b.id) + '\')" onmouseleave="' + o.hover + '(null)"><rect x="4" y="' + b.y + '" width="' + (CM.LABEL - 8) + '" height="' + b.h + '" fill="transparent"/>' +
      rows.map((t, k) => '<text x="14" y="' + (b.rowY + 15 + k * 17) + '" class="cmap-gname" style="fill:' + o.color(b.id) + '">' + esc(t) + '</text>').join('') +
      '<text x="14" y="' + (b.rowY + 14 + rows.length * 17) + '" class="cmap-sub">' + b.n + ' chapter' + (b.n > 1 ? 's' : '') + '</text></g>';
  });
  const nets = new Map(); l.lines.forEach((x, i) => { x.i = i; (nets.get(x.net) || nets.set(x.net, []).get(x.net)).push(x); });
  // chapters of one group share a colour; their trunks take turns at three shades of it, so neighbours tell apart
  const nth = {}, shade = {};
  l.boxes.forEach(b => { if (l.lines.some(x => x.from === b.id)) { const k = nth[b.c.group_id] = (nth[b.c.group_id] || 0) + 1; shade[b.id] = [col[b.id], 'color-mix(in srgb, ' + col[b.id] + ' 55%, #fff)', 'color-mix(in srgb, ' + col[b.id] + ' 68%, #000)'][(k - 1) % 3]; } });
  const cls = x => 'cmap-line' + (x.two ? ' two' : x.up ? ' up' : '');
  const draw = x => '<path class="' + cls(x) + '" data-i="' + x.i + '" d="' + cmPath(x.pts) + '" style="stroke:' + (x.two ? '' : shade[x.from]) + '"/>' + cmArrow(x.pts, x.two ? '' : shade[x.from]) + (x.two ? cmArrow([...x.pts].reverse(), '') : '');
  s += '<g class="cmap-lines">' + [...nets.values()].map(n => '<g>' + n.map(x => '<path class="cmap-halo" d="' + cmPath(x.pts) + '"/>').join('') + n.map(draw).join('') +
    n.map(x => '<path class="cmap-touch" d="' + cmPath(x.pts) + '"><title>' + esc(cmLineTip(x, name)) + '</title></path>').join('') + '</g>').join('') + '</g><g class="cmap-hot"></g>';
  l.boxes.forEach(b => {
    const ins = l.links.filter(k => k.to === b.id).map(k => k.from), outs = l.links.filter(k => k.from === b.id).map(k => k.to), icon = amIcon(b.c), bad = !b.c.quests;
    const max = Math.floor((b.w - 40) / 6.6), t = b.c.title.length > max ? b.c.title.slice(0, max - 1) + '…' : b.c.title;
    s += '<g class="cmap-box' + (bad ? ' empty' : '') + '" data-id="' + esc(b.id) + '" onclick="' + o.pick + '(\'' + esc(b.id) + '\')" onmouseenter="' + o.hover + '(\'' + esc(b.id) + '\')" onmouseleave="' + o.hover + '(null)"><title>' +
      esc(b.c.title + (b.c.group ? ' (' + b.c.group + ')' : '') + '\n' + (bad ? '⚠ No quests: empty, fix before export' : b.c.quests + ' quests') + '\nNeeds: ' + (list(ins) || 'nothing, it can start from the beginning') + '\nOpens: ' + (list(outs) || 'no other chapter') + '\nClick for its page') + '</title>' +
      '<rect x="' + b.x + '" y="' + b.y + '" width="' + b.w + '" height="' + b.h + '" rx="8" style="stroke:' + (bad ? '' : col[b.id]) + '"/>' +
      (icon ? '<image href="' + icon + '" x="' + (b.x + 10) + '" y="' + (b.y + 9) + '" width="16" height="16" style="image-rendering:pixelated" onerror="this.remove()"/>' : '') +
      '<text x="' + (b.x + (icon ? 32 : 12)) + '" y="' + (b.y + 22) + '">' + (bad ? '⚠ ' : '') + esc(t) + '</text></g>';
  });
  return s + '</svg>';
}
function cmLineTip(x, name) {
  const a = name[x.from], b = name[x.to], q = x.link.lines;
  if (x.two) return a + ' and ' + b + ' open parts of each other:\nsome quests in ' + b + ' need ' + a + ', and some in ' + a + ' need ' + b + '.';
  return b + ' needs ' + a + (q.length ? '\n' + q.slice(0, 5).map(k => '“' + k.title + '” needs “' + k.needs_title + '”').join('\n') + (q.length > 5 ? '\nand ' + (q.length - 5) + ' more' : '') : '') + (x.up ? '\nThis one runs back up: it opens part of a chapter higher on the map.' : '');
}
// right-angled points as a path with rounded corners
function cmPath(p) {
  let s = 'M' + p[0];
  for (let i = 1; i < p.length; i++) {
    const [x0, y0] = p[i - 1], [x1, y1] = p[i], n = p[i + 1];
    if (!n) { s += 'L' + x1 + ',' + y1; break; }
    const a = Math.hypot(x1 - x0, y1 - y0), b = Math.hypot(n[0] - x1, n[1] - y1), r = Math.min(7, a / 2, b / 2);
    if (!a || !b) continue;
    s += 'L' + (x1 - (x1 - x0) / a * r) + ',' + (y1 - (y1 - y0) / a * r) + 'Q' + x1 + ',' + y1 + ' ' + (x1 + (n[0] - x1) / b * r) + ',' + (y1 + (n[1] - y1) / b * r);
  }
  return s;
}
function cmArrow(p, c) {
  const [x, y] = p[p.length - 1], d = y > p[p.length - 2][1] ? -1 : 1;
  return '<path class="cmap-arrow" d="M' + x + ',' + y + 'l-4.5,' + 8 * d + 'h9z" style="fill:' + c + '"/>';
}

// In a worker this file only answers: data and options in, picture out. It is slow enough (a second or two) to freeze a page.
if (typeof WorkerGlobalScope !== 'undefined') self.onmessage = e => self.postMessage(cmLayout(e.data.map, e.data.o));
if (typeof module !== 'undefined') module.exports = {cmGraph, cmLayout, cmPlace, cmPath};
