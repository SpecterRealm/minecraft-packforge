// The chapter page (PF-72): one quest chapter with its art, icon and label, where it sits among the chapters,
// its quests in an order that works, and its checks. Each quest links to its own page (questpage.js).
'use strict';

let _cp = null, _cpTab = 'ov';

// The Chapters page has three tabs beside the chapter list: Map (how chapters open each other), Chapter
// (the picked chapter's page) and Layout (the chapter as the game shows it). #chapter/<id> opens Chapter.
async function openChapterPage(id) {
  if (decodeURIComponent((location.hash.match(/^#chapter\/(.+)$/) || [])[1] || '') !== id) {
    location.hash = 'chapter/' + encodeURIComponent(id);      // handleHash comes back here
    return;
  }
  if (_qTabCur === 'map') _qTabCur = 'chapter';
  goView('quests');
  setNavActive('nav-quests');
  await loadQuests();
  if (!_qChapter || _qChapter.id !== id) await openChapter(id);
  qTab(_qTabCur);
}

function qTab(t) {
  _qTabCur = t;
  document.querySelectorAll('.qs-map').forEach(a => a.classList.toggle('active', t === 'map'));
  if (t === 'map') document.querySelectorAll('.qs-chapter.active').forEach(e => e.classList.remove('active'));
  const top = document.getElementById('cp-top'); if (top) top.hidden = t === 'map';
  if (t === 'layout') { _cpTab = 'layout'; document.querySelectorAll('#cp-top .cp-tabs .mp-tab').forEach(a => a.classList.toggle('on', a.dataset.t === 'layout')); }
  else if (t === 'chapter' && _cpTab === 'layout') _cpTab = 'ov';
  document.querySelectorAll('#view-quests .q-pane').forEach(p => p.hidden = p.dataset.t !== t);
  const det = document.getElementById('q-detail'); if (t !== 'layout' && det) det.classList.remove('open');
  if (t === 'map') { cmLoad(); if (location.hash !== '#quests') history.replaceState(null, '', '#quests'); }
  else if (_qChapter && location.hash !== '#chapter/' + encodeURIComponent(_qChapter.id)) history.replaceState(null, '', '#chapter/' + encodeURIComponent(_qChapter.id));
  if (t !== 'map') { if (_qChapter && (!_cp || _cp.id !== _qChapter.id)) loadChapterPage(_qChapter.id); else if (!_qChapter) document.getElementById('chapter-page').innerHTML = '<div class="q-sub">Pick a chapter on the left.</div>'; else if (t === 'chapter') cpTab(_cpTab); }
  if (t === 'layout') setTimeout(qFit, 0);
}

/* ---------- Map: chapters as boxes, an arrow where a quest in one needs a quest in another ---------- */
let _cm = null, _cmOn = null;
async function cmLoad() {
  const box = document.getElementById('q-map');
  if (!_cm) {
    try { _cm = await api('/api/quests/chaptermap'); } catch (e) { box.innerHTML = '<div class="loading">' + esc(e.message) + '</div>'; return; }
    if (_qTree) _renderQSide();          // the chapter list's group dots take the map's colours
  }
  cmDraw();
}
// one colour per chapter group, in book order, so a group's chapters read as one family on the map
const CM_COLORS = ['#6aa7ff', '#4fbf8a', '#e0a040', '#c678dd', '#e06c75', '#56b6c2', '#ff9ec7', '#98c379', '#b0a0ff', '#d19a66'];
function cmColor(gid) { const i = (_cm.groups || []).findIndex(g => g.id === gid); return gid === '' || i < 0 ? '#8a93aa' : CM_COLORS[i % CM_COLORS.length]; }
// chaptermap.js works out and draws the picture; this puts it on the page and lights up the way to a chapter.
let _cmHover = null, _cmAll = false, _cmLay = null, _cmDone = {}, _cmFor = null, _cmSig = '', _cmWorker;
function cmWidth() { const w = document.getElementById('cm-svg-box')?.clientWidth || 0; return Math.max(640, Math.min(1500, Math.floor(w / 40) * 40)); }
function cmDraw() {
  const m = _cm, box = document.getElementById('q-map'), g = cmGraph(m), few = g.drawn(false).length, most = g.drawn(true).length;
  const loose = [...g.loose].sort((a, b) => a.title.localeCompare(b.title));
  _cmHover = null; _cmLay = null;
  box.innerHTML = '<h2>Chapters map</h2><div class="q-sub">Read it from the top down. Each stage of play is a row, and a line runs from a chapter to the ones it helps open.</div>' +
    cmEmpty(m) +
    (few ? (most > few ? '<label class="cmap-all"><input type="checkbox"' + (_cmAll ? ' checked' : '') + ' onchange="_cmAll=this.checked;cmPaint()"> Show every link <span class="q-sub">' + 'adds ' + (most - few) + ' that a longer path on the map already covers</span></label>' : '') +
      '<div id="cm-say" class="cmap-say"></div><div id="cm-svg-box"></div>' : '<div class="q-sub" style="margin:10px 0">No quest in one chapter needs a quest in another yet.</div>') +
    (loose.length ? '<h4>Not linked to any other chapter</h4><div class="mod-tile-pills">' + loose.map(c => '<a class="cat-pill" style="--c:' + (c.quests ? cmColor(c.group_id) : '#d04848') + ';cursor:pointer" onclick="openChapterPage(\'' + esc(c.id) + '\')" title="' + (c.quests ? c.quests + ' quests' : 'No quests: it would ship as an empty page') + '">' + (c.quests ? '' : '⚠ ') + esc(c.title) + '</a>').join('') + '</div>' : '');
  if (few) { cmSay(null); cmPaint(); }
}
// pictures already worked out for these chapters, by width and choice of links; kept in the browser between visits,
// because working one out takes seconds, or minutes while a game is running
function cmKept(m) {
  // only what the layout goes by: editing a quest keeps the picture
  const t = JSON.stringify([CM.V, (m.groups || []).map(g => [g.id, g.title]), m.chapters.map(c => [c.id, c.title, c.group_id]), m.links.map(l => [l.from, l.to])]);
  let h = 0; for (let i = 0; i < t.length; i++) h = (h * 31 + t.charCodeAt(i)) | 0;
  _cmFor = m; _cmDone = {}; _cmSig = t.length + ':' + h;
  try { const k = JSON.parse(localStorage.getItem('pf-chaptermap')); if (k && k.sig === _cmSig) _cmDone = k.done; } catch (e) { /* none kept */ }
}
function cmKeep(key, layout) {
  _cmDone[key] = layout;
  const old = Object.keys(_cmDone); if (old.length > 6) delete _cmDone[old[0]];
  try { localStorage.setItem('pf-chaptermap', JSON.stringify({sig: _cmSig, done: _cmDone})); } catch (e) { /* no room: it is worked out again next time */ }
}
// a kept picture takes its quest counts, icons and link details from the chapters as they are now
function cmFresh(l, m) {
  const c = new Map(m.chapters.map(x => [x.id, x])), k = new Map(m.links.map(x => [x.from + ' ' + x.to, x.lines || []]));
  l.boxes.forEach(b => b.c = c.get(b.id));
  [...l.links, ...l.lines.map(x => x.link)].forEach(x => x.lines = k.get(x.from + ' ' + x.to));
}
// draw the map for the width and choice of links on show
function cmPaint() {
  const el = document.getElementById('cm-svg-box'); if (!el || !el.clientWidth) return;
  if (_cmFor !== _cm) cmKept(_cm);
  const m = _cm, o = {width: cmWidth(), all: _cmAll}, key = o.width + (o.all ? ' all' : '');
  const show = l => {
    if (_cm !== m || key !== cmWidth() + (_cmAll ? ' all' : '') || !el.isConnected) return;
    cmFresh(l, m); _cmLay = l; el.innerHTML = cmSvg(l, {color: cmColor, pick: 'openChapterPage', hover: 'cmFocus', hoverGroup: 'cmFocusGroup'});
  };
  if (_cmDone[key]) { show(_cmDone[key]); return; }
  if (!el.firstChild) el.innerHTML = '<div class="loading">Drawing the map…</div>';
  const got = l => { if (_cmFor === m) cmKeep(key, l); show(l); }, here = () => got(cmLayout(m, o));
  if (_cmWorker) _cmWorker.terminate();
  try { _cmWorker = new Worker('/static/chaptermap.js'); } catch (e) { here(); return; }
  _cmWorker.onmessage = e => got(e.data);
  _cmWorker.onerror = here;
  _cmWorker.postMessage({map: m, o});
}
let _cmSize = 0;
window.addEventListener('resize', () => { clearTimeout(_cmSize); _cmSize = setTimeout(() => { if (_cm && _qTabCur === 'map') cmPaint(); }, 200); });
// empty chapters and groups would ship as blank pages and headings: say so at the top of the map
function cmEmpty(m) {
  const ch = m.chapters.filter(c => !c.quests), gr = (m.groups || []).filter(g => g.id && !g.chapters);
  if (!ch.length && !gr.length) return '';
  return '<div class="qp-probs" style="border-color:#d04848"><div>⚠ Empty, so it would ship as garbage: ' +
    [...ch.map(c => '<a onclick="openChapterPage(\'' + esc(c.id) + '\')">' + esc(c.title) + '</a> (chapter, no quests)'),
     ...gr.map(g => '<b>' + esc(g.title) + '</b> (group, no chapters)')].join(', ') + '. Fill them or delete them before export.</div></div>';
}
// the line above the map: what the chapter under the mouse needs and opens
function cmSay(id) {
  const el = document.getElementById('cm-say'); if (!el) return;
  const t = Object.fromEntries(_cm.chapters.map(c => [c.id, c.title])), names = a => a.map(x => esc(t[x])).sort((a, b) => a.localeCompare(b)).join(', ');
  if (!id) { el.innerHTML = 'Hover a chapter to light up the way to it and what it opens. Click it for its page.'; return; }
  const ins = _cm.links.filter(l => l.to === id).map(l => l.from), outs = _cm.links.filter(l => l.from === id).map(l => l.to);
  const bare = _cmLay ? outs.filter(x => !_cmLay.lines.some(l => (l.from === id && l.to === x) || (l.two && l.to === id && l.from === x))).length : 0;
  el.innerHTML = '<b>' + esc(t[id]) + '</b> needs ' + (ins.length ? names(ins) : 'nothing') + '. ' + (outs.length ? 'It helps open ' + outs.length + ': ' + names(outs) + '.' : 'It opens no other chapter.') +
    (bare ? ' ' + bare + ' of these ' + (bare > 1 ? 'have' : 'has') + ' no line: a longer path covers ' + (bare > 1 ? 'them' : 'it') + '.' : '');
}
// hover (on the map or the chapter list): light up every chapter on the way to it, and the ones it opens next
function cmFocus(id) {
  const box = document.getElementById('q-map'); if (!box || !_cm || !box.offsetParent || id === _cmHover) return;
  _cmHover = id;
  cmSay(id);
  if (!id || !_cmLay || !_cmLay.boxes.some(b => b.id === id)) { cmLight(null); return; }
  const way = new Set([id]), todo = [id], links = _cmLay.links;
  while (todo.length) { const x = todo.pop(); links.forEach(l => { if (l.to === x && !l.back && !way.has(l.from)) { way.add(l.from); todo.push(l.from); } }); }
  const next = new Set(links.filter(l => l.from === id).map(l => l.to));
  cmLight(new Set([...way, ...next]), l => (way.has(l.from) && way.has(l.to)) || l.from === id || (l.two && l.to === id), id);
}
// light up one group's chapters (from its name on the map or its heading in the chapter list)
function cmFocusGroup(gid) {
  const box = document.getElementById('q-map'); if (!box || !_cm || !box.offsetParent) return;
  _cmHover = 'group:' + gid;
  const on = new Set(_cm.chapters.filter(c => c.group_id === gid).map(c => c.id));
  cmLight(on, l => on.has(l.from) && on.has(l.to));
}
// everything but the lit chapters and lines steps back; null brings it all back
function cmLight(on, line, id) {
  const svg = document.querySelector('#cm-svg-box svg'); if (!svg) return;
  svg.classList.toggle('dim', !!on);
  svg.querySelectorAll('.cmap-box').forEach(b => { b.classList.toggle('lit', !!on && on.has(b.dataset.id)); b.classList.toggle('on', b.dataset.id === id); });
  svg.querySelector('.cmap-hot').innerHTML = on ? _cmLay.lines.filter(line).map(l => {
    const p = svg.querySelector('.cmap-line[data-i="' + l.i + '"]'); let s = p.outerHTML;
    for (let n = p.nextElementSibling, k = 0; k < (l.two ? 2 : 1); k++, n = n.nextElementSibling) s += n.outerHTML;
    return s;
  }).join('') : '';
}

/* ---------- Chapter settings: name, icon, group and order; saved to the draft, written by export ---------- */
function cpSettings(c) {
  const st = c.settings || {}, groups = (_qTree.groups || []).filter(g => g.id);
  return '<div class="cp-set">' +
    '<label class="qb-field"><span>Name</span><input id="cs-title" class="qb-wide" value="' + esc(st.title || c.title) + '" onchange="csSave({title:this.value})"></label>' +
    '<div class="qb-field"><span>Icon</span><div class="cs-icon"><a class="cs-cur" onclick="iconPick()" title="Choose an icon">' + (_qIconHtml(st.icon, 40) || '<span class="q-sub">none</span>') + '</a>' +
      '<div><button class="btn-sm qb-pri" onclick="iconPick()">Choose icon…</button>' + (st.icon ? ' <button class="btn-sm" onclick="csSave({icon:null})">No icon</button>' : '') +
      '<div class="q-sub">' + esc(st.icon ? (st.icon.item ? 'Item: ' + st.icon.item : 'Image: ' + st.icon.image) : 'An item or an image from the pack; you can upload one too.') + '</div></div></div></div>' +
    '<label class="qb-field"><span>Chapter group</span><select class="qb-kind" onchange="csSave({group:this.value})">' +
      groups.map(g => '<option value="' + esc(g.id) + '"' + (g.id === st.group ? ' selected' : '') + '>' + esc(g.title) + '</option>').join('') +
      '<option value=""' + (!st.group ? ' selected' : '') + '>No group</option></select></label>' +
    '<div class="qb-field"><span>Order</span><div><b>' + (st.place || '?') + '</b> of ' + (st.of || '?') + ' in ' + esc(st.group_title || 'its group') + ' ' +
      '<button class="btn-sm" ' + (st.place > 1 ? '' : 'disabled ') + 'onclick="csOrder(-1)">▲ Up</button> <button class="btn-sm" ' + (st.place < st.of ? '' : 'disabled ') + 'onclick="csOrder(1)">▼ Down</button>' +
      '<div class="q-sub">The order the chapter list shows in the game. The list on the left shows the same order.</div></div></div>' +
    '<div class="q-sub" id="cs-saved">' + (st.edited || c.new ? 'Changed here: export writes it into the chapter file.' : 'As in the game.') + '</div></div>';
}
/* ---------- icon picker: items or the pack's images, searched by name, shown small; upload adds one ---------- */
let _ip = {tab: 'images', q: '', imgs: null};
async function iconPick() {
  document.getElementById('icon-pick')?.remove();
  const el = document.createElement('div'); el.id = 'icon-pick';
  el.innerHTML = '<div class="qb-modal" onclick="if(event.target===this)this.parentElement.remove()"><div class="qb-dlg ip-dlg"><h3>Choose an icon</h3>' +
    '<div class="mp-tabs"><a class="mp-tab" data-t="images" onclick="ipTab(\'images\')">Pack images</a><a class="mp-tab" data-t="items" onclick="ipTab(\'items\')">Items</a></div>' +
    '<div class="ip-bar"><input id="ip-q" class="qb-wide" placeholder="Search by name" oninput="_ip.q=this.value;ipDraw()">' +
    '<label class="btn-sm ip-up" title="Add a PNG to the pack: export writes it into kubejs/assets">Upload image…<input type="file" accept="image/png" hidden onchange="ipUpload(this.files[0])"></label></div>' +
    '<div id="ip-grid" class="ip-grid"></div>' +
    '<div class="qb-dlg-foot"><span class="q-sub" id="ip-note"></span><span class="q-sp"></span><button class="btn-sm" onclick="document.getElementById(\'icon-pick\').remove()">Cancel</button></div></div></div>';
  document.body.appendChild(el);
  _ip.q = ''; _ip.imgs = null;
  ipTab(_ip.tab); document.getElementById('ip-q').focus();
}
function ipTab(t) {
  _ip.tab = t;
  document.querySelectorAll('#icon-pick .mp-tab').forEach(a => a.classList.toggle('on', a.dataset.t === t));
  document.querySelector('#icon-pick .ip-up').style.display = t === 'images' ? '' : 'none';
  ipDraw();
}
async function ipDraw() {
  const box = document.getElementById('ip-grid'); if (!box) return;
  const words = _ip.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (_ip.tab === 'images') {
    if (!_ip.imgs) { box.innerHTML = '<div class="loading">Loading…</div>'; _ip.imgs = (await api('/api/pack/images')).images; }
    const hits = _ip.imgs.filter(i => words.every(w => (i.name + ' ' + i.ref).toLowerCase().includes(w)));
    document.getElementById('ip-note').textContent = hits.length + ' of ' + _ip.imgs.length + ' images in the pack';
    box.innerHTML = hits.map(i => '<a class="ip-tile" title="' + esc(i.ref) + '" onclick="ipChoose({image:\'' + esc(i.ref) + '\'})"><img src="' + _packAsset(i.ref) + '" loading="lazy">' +
      '<span>' + esc(i.name) + '</span>' + (i.new ? '<span class="cat-pill sm" style="--c:#4fbf8a">uploaded</span>' : '') + '</a>').join('') || '<div class="q-sub">No image matches. Upload one?</div>';
  } else {
    clearTimeout(_ip.t);
    if (!words.length) { box.innerHTML = '<div class="q-sub">Type a name to find an item.</div>'; document.getElementById('ip-note').textContent = ''; return; }
    _ip.t = setTimeout(async () => {
      const d = await api('/api/items?q=' + encodeURIComponent(_ip.q.trim()) + '&limit=60');
      document.getElementById('ip-note').textContent = (d.total || (d.items || []).length) + ' items match';
      box.innerHTML = (d.items || []).map(i => '<a class="ip-tile" title="' + esc(i.id) + '" onclick="ipChoose({item:\'' + esc(i.id) + '\'})">' + _craftImg(i.id, 32) + '<span>' + esc(i.name) + '</span></a>').join('') || '<div class="q-sub">No item matches.</div>';
    }, 200);
  }
}
function ipChoose(icon) { document.getElementById('icon-pick')?.remove(); csSave({icon}); }
function ipUpload(file) {
  if (!file) return;
  const r = new FileReader();
  r.onload = async () => {
    const res = await post('/api/pack/images/upload', {name: file.name, data: r.result});
    if (res.error) { alert(res.error); return; }
    _ip.imgs = null; _ip.q = ''; document.getElementById('ip-q').value = ''; await ipDraw();
    document.getElementById('ip-note').textContent = 'Uploaded ' + res.ref + '. Click it to use it.';
  };
  r.readAsDataURL(file);
}
document.addEventListener('keydown', e => { if (e.key === 'Escape') document.getElementById('icon-pick')?.remove(); });

let _csT = null;
function csIconSearch(q) {
  clearTimeout(_csT);
  _csT = setTimeout(async () => {
    const box = document.getElementById('cs-icon-hits'); if (!box) return;
    if (q.trim().length < 2) { box.innerHTML = ''; return; }
    const d = await api('/api/items?q=' + encodeURIComponent(q.trim()) + '&limit=24');
    box.innerHTML = (d.items || []).map(i => '<a class="cs-hit" title="' + esc(i.name + ' (' + i.id + ')') + '" onclick="csSave({icon:{item:\'' + esc(i.id) + '\'}})">' + _craftImg(i.id, 28) + '</a>').join('') || '<span class="q-sub">No item matches.</span>';
  }, 200);
}
async function csAfter(r) {
  if (r.error) { alert(r.error); return; }
  const id = _cp.id, y = document.getElementById('chapter-page').scrollTop; _cpTab = 'settings';
  await chReload(); await openChapter(id); await loadChapterPage(id);
  document.getElementById('chapter-page').scrollTop = y;
}
async function csSave(body) { csAfter(await post('/api/quests/chapters/' + encodeURIComponent(_cp.id) + '/settings', body)); }
async function csOrder(step) { csAfter(await post('/api/quests/chapters/' + encodeURIComponent(_cp.id) + '/order', {step})); }

/* ---------- New chapter group: a title, nothing made until Create ---------- */
function grNew() {
  document.getElementById('gr-new')?.remove();
  const el = document.createElement('div'); el.id = 'gr-new';
  el.innerHTML = '<div class="qb-modal" onclick="if(event.target===this)this.parentElement.remove()"><div class="qb-dlg"><h3>New chapter group</h3><div class="qb-dlg-body">' +
    '<label class="qb-field"><span>Title</span><input id="gr-new-title" class="qb-wide" placeholder="The heading the player sees over its chapters" onkeydown="if(event.key===\'Enter\')grNewSave()"></label>' +
    '<div class="q-sub">It goes last in the chapter list, empty. Put chapters in it with + New chapter. It lives in the draft until export writes it.</div></div>' +
    '<div class="qb-dlg-foot"><span class="q-sp"></span><button class="btn-sm" onclick="document.getElementById(\'gr-new\').remove()">Cancel</button><button class="btn-sm qb-pri" onclick="grNewSave()">Create</button></div></div></div>';
  document.body.appendChild(el); document.getElementById('gr-new-title').focus();
}
async function grNewSave() {
  const title = document.getElementById('gr-new-title').value.trim();
  if (!title) { document.getElementById('gr-new-title').focus(); return; }
  const r = await post('/api/quests/groups/new', { title });
  if (r.error) { alert(r.error); return; }
  document.getElementById('gr-new').remove();
  await chReload(); if (_qTabCur === 'map') cmLoad();
}
async function grDelete(id, isNew) {
  if (!confirm(isNew ? 'Delete this chapter group? It was only made here.'
                     : 'Delete this chapter group? It came from the game: export takes it out of chapter_groups.snbt.')) return;
  const r = await post('/api/quests/groups/' + encodeURIComponent(id) + '/delete', {});
  if (r.error) { alert(r.error); return; }
  await chReload(); if (_qTabCur === 'map') cmLoad();
}

/* ---------- New chapter: a small form; nothing is made until Create ---------- */
function chNew() {
  document.getElementById('ch-new')?.remove();
  const groups = (_qTree.groups || []).filter(g => g.id);
  const el = document.createElement('div'); el.id = 'ch-new';
  el.innerHTML = '<div class="qb-modal" onclick="if(event.target===this)this.parentElement.remove()"><div class="qb-dlg"><h3>New chapter</h3><div class="qb-dlg-body">' +
    '<label class="qb-field"><span>Title</span><input id="ch-new-title" class="qb-wide" placeholder="What the player sees in the chapter list" onkeydown="if(event.key===\'Enter\')chNewSave()"></label>' +
    '<label class="qb-field"><span>Chapter group</span><select id="ch-new-group" class="qb-kind">' + groups.map(g => '<option value="' + esc(g.id) + '"' + (_qChapter && g.chapters.some(c => c.id === _qChapter.id) ? ' selected' : '') + '>' + esc(g.title) + '</option>').join('') +
      '<option value="">No group</option></select></label>' +
    '<div class="q-sub">It goes last in its group, empty. Add quests on its Chapter tab. It lives in the draft until export writes its file.</div></div>' +
    '<div class="qb-dlg-foot"><span class="q-sp"></span><button class="btn-sm" onclick="document.getElementById(\'ch-new\').remove()">Cancel</button><button class="btn-sm qb-pri" onclick="chNewSave()">Create</button></div></div></div>';
  document.body.appendChild(el); document.getElementById('ch-new-title').focus();
}
async function chNewSave() {
  const title = document.getElementById('ch-new-title').value.trim(), group = document.getElementById('ch-new-group').value;
  if (!title) { document.getElementById('ch-new-title').focus(); return; }
  const r = await post('/api/quests/chapters/new', { title, group });
  if (r.error) { alert(r.error); return; }
  document.getElementById('ch-new').remove();
  await chReload();
  _qTabCur = 'chapter'; openChapterPage(r.id);
}
async function chDelete(id, isNew, n) {
  const where = n ? ' Its ' + n + ' quest' + (n > 1 ? 's move' : ' moves') + ' to No chapter yet, in the draft.' : ' It has no quests.';
  if (!confirm(isNew ? 'Delete this chapter? It was only made here.' + where
                     : 'Delete this chapter? It came from the game: export removes its file from the pack.' + where)) return;
  const r = await post('/api/quests/chapters/' + encodeURIComponent(id) + '/delete', {});
  if (r.error) { alert(r.error); return; }
  _qChapter = null; _cp = null;
  await chReload(); qTab('map');
}
async function chReload() { _cm = null; _qlData = null; _qTree = await api('/api/quests'); _renderQSide(); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') { document.getElementById('ch-new')?.remove(); document.getElementById('gr-new')?.remove(); } });

async function loadChapterPage(id) {
  const box = document.getElementById('chapter-page');
  box.innerHTML = '<div class="loading">Loading…</div>';
  try { _cp = await api('/api/quests/chapterpage/' + encodeURIComponent(id)); }
  catch (e) { box.innerHTML = '<div class="loading">' + esc(e.message) + '</div>'; return; }
  renderChapterPage();
}

// the chapter's tabs; Layout is the quest-book canvas, the rest are panes of the chapter page
function cpTab(t) {
  _cpTab = t;
  if (t === 'layout') { if (_qTabCur !== 'layout') qTab('layout'); }
  else if (_qTabCur === 'layout') qTab('chapter');
  document.querySelectorAll('#cp-top .cp-tabs .mp-tab').forEach(a => a.classList.toggle('on', a.dataset.t === t));
  document.querySelectorAll('#chapter-page .cp-pane').forEach(p => p.hidden = p.dataset.t !== t);
}

function cpLayout(id) { qmOpen(id).then(() => { if (!_qLayoutOpen) qLayoutToggle(); }); }

// how many quests a chapter can hold before it gets too busy to read; kept in this browser
function cpLimit() { return +(localStorage.getItem('pf-quest-limit') || 25); }
function cpSetLimit(v) { v = Math.max(1, Math.round(+v) || 25); localStorage.setItem('pf-quest-limit', v); renderChapterPage(); }

// what mods the chapter needs, and which captured packs could hold it
function cpMods(c) {
  const mods = c.mods.length ? '<div class="mod-tile-pills">' + c.mods.map(m => '<a class="cat-pill" style="--c:#6aa7ff;cursor:pointer" onclick="location.hash=\'mod/' + esc(m.id) + '\'" title="Needed for: ' +
      esc(m.via.slice(0, 8).join(', ') + (m.via.length > 8 ? ' and ' + (m.via.length - 8) + ' more' : '')) + '">' + esc(m.name) + ' <span class="mf-note">' + m.quests + '</span></a>').join('') + '</div>'
    : '<div class="q-sub">Nothing beyond Minecraft itself.</div>';
  const fit = f => {
    if (!f.captured) return '<div class="qp-line"><b>' + esc(f.pack) + '</b> <span class="q-sub">not captured yet, so it can\'t be checked</span></div>';
    const bad = f.missing_mods.length || f.missing_items.length;
    return '<div class="qp-line">' + (bad ? '✖ ' : '✓ ') + '<b>' + esc(f.pack) + '</b>' + (f.here ? ' <span class="q-sub">(this pack)</span>' : '') +
      (bad ? ': doesn\'t have ' + (f.missing_mods.length ? f.missing_mods.map(m => esc(m.name)).join(', ') : '') +
        (f.missing_items.length ? (f.missing_mods.length ? '; ' : '') + f.missing_items.length + ' item' + (f.missing_items.length > 1 ? 's' : '') + ' its quests ask for' : '') : ': has every mod and item it needs') +
      (f.untraced.length ? ' <span class="q-sub">· ' + f.untraced.length + ' item' + (f.untraced.length > 1 ? 's' : '') + ' there with no traced way to make: ' +
        f.untraced.slice(0, 6).map(i => '<a onclick="goItem(\'' + esc(i.id) + '\')">' + esc(i.name) + '</a>').join(', ') + (f.untraced.length > 6 ? '…' : '') + '</span>' : '') + '</div>';
  };
  return '<h4>Mods it needs</h4><div class="q-sub" style="margin-bottom:6px">Every mod on the easiest way to get what its quests ask for, plus the mods of what they give. The number is how many of its quests need it. Hover for the items.</div>' + mods +
    '<h4>Packs it fits</h4><div class="q-sub" style="margin-bottom:6px">A pack fits when it has every mod and item above.</div>' + c.fits.map(fit).join('');
}

async function cpNotes(text) {
  await post('/api/quests/chapternotes/' + encodeURIComponent(_cp.id), { text });
  _cp.notes = text;
  const el = document.getElementById('cp-notes-saved'); if (el) el.textContent = 'Saved.';
}

// move a quest into this chapter, or out of it ('' = no chapter: a draft); then everything that shows it reloads
async function cpMove(qid, chapter) {
  const r = await post('/api/quests/edit/' + encodeURIComponent(qid) + '/move', { chapter });
  if (r.error) { alert(r.error); return; }
  _cm = null; _qlData = null;
  const id = _cp.id; _cp = null;
  _qTree = await api('/api/quests'); _renderQSide();
  await openChapter(id); await loadChapterPage(id); cpTab('quests');
  if (document.getElementById('cp-add-box') && _cpAdd) cpAddOpen();
}
let _cpAdd = null;
async function cpAddOpen() {
  const box = document.getElementById('cp-add-box');
  if (!_qlData) _qlData = await api('/api/quests/list');
  _cpAdd = _cpAdd || { q: '' };
  box.innerHTML = '<div class="cp-addbox"><input id="cp-add-q" type="search" class="cl-q" placeholder="Search quests by name, item or mod" value="' + esc(_cpAdd.q) + '" oninput="_cpAdd.q=this.value;cpAddList()">' +
    ' <a onclick="_cpAdd=null;document.getElementById(\'cp-add-box\').innerHTML=\'\'">close</a><div id="cp-add-list"></div></div>';
  cpAddList(); document.getElementById('cp-add-q').focus();
}
function cpAddList() {
  const q = _cpAdd.q.trim().toLowerCase(), words = q.split(/\s+/).filter(Boolean), here = _cp.id;
  const pool = _qlData.unplaced.concat(_qlData.quests).filter(r => r.chapter !== here)
    .filter(r => words.every(w => [r.title, r.chapter_title, r.find || '', ...(r.mods || [])].join(' ').toLowerCase().includes(w)));
  // no chapter yet first, then each other chapter A to Z, its quests A to Z
  const groups = {}, label = {};
  pool.forEach(r => { (groups[r.chapter || ''] ||= []).push(r); label[r.chapter || ''] = r.chapter ? r.chapter_title + (r.group ? ' · ' + r.group : '') : 'No chapter yet'; });
  const names = Object.keys(groups).sort((a, b) => (a === '' ? -1 : b === '' ? 1 : label[a].localeCompare(label[b])));
  document.getElementById('cp-add-list').innerHTML = '<div class="q-sub">' + pool.length + ' quest' + (pool.length === 1 ? '' : 's') + ' not in this chapter. Click one to move it here; it leaves its old chapter.</div>' +
    (names.length ? names.map(n => '<details class="cp-addgrp"' + (n === '' || q || names.length < 3 ? ' open' : '') + '><summary>' + esc(label[n]) + ' <span class="mf-note">' + groups[n].length + '</span></summary>' +
      groups[n].sort((a, b) => a.title.localeCompare(b.title)).map(r => '<div class="cp-q" onclick="cpMove(\'' + esc(r.id) + '\',\'' + esc(here) + '\')" title="Move it into this chapter">' +
        '<span class="q-row-ico">' + _qIconHtml(r.icon, 20) + '</span><span class="cp-q-title">' + esc(r.title) + '</span><span class="q-sp"></span><b>+ add</b></div>').join('') + '</details>').join('')
      : '<div class="q-sub">' + (q ? 'No quest matches.' : 'Every quest is already here.') + '</div>');
}

const _CP_KIND = {untaught: 'taught late', early: 'too early', repeat: 'repeat', untraced: 'can\'t trace'};

function renderChapterPage() {
  const c = _cp, box = document.getElementById('chapter-page'), k = c.checks;
  const chLink = x => '<a onclick="openChapterPage(\'' + esc(x.id) + '\')">' + esc(x.title) + '</a>';
  const problemQuests = c.quests.filter(q => Object.keys(q.problems).length).length;
  const nChecks = k.dupes.length + k.loops.length + (k.suggest.length ? 1 : 0) + (k.repeats ? 1 : 0) + k.untaught.length + k.early.length + k.unreachable.length;
  const rt = amRuleText(c.rule);
  const over = c.quests.length > cpLimit();
  const nChecks2 = nChecks + (over ? 1 : 0) + (c.quests.length ? 0 : 1);
  const tabs = [['ov', 'Overview'], ['settings', 'Settings'], ['quests', 'Quests', c.quests.length], ['layout', 'Layout'], ['mods', 'Mods', c.mods.length], ['checks', 'Checks', nChecks2 || '✓']];
  const art = c.images.length ? c.images.map(im => '<figure class="cp-art"><img src="' + _packAsset(im.image) + '" onerror="this.replaceWith(Object.assign(document.createElement(\'div\'),{className:\'q-sub\',textContent:\'picture not found\'}))">' +
      '<figcaption class="q-sub">' + esc(im.image) + '<br>' + im.width + ' × ' + im.height + ' at ' + im.x + ', ' + im.y + (im.order < 0 ? ' · behind the quests' : '') + '</figcaption></figure>').join('')
    : '<div class="q-sub">No pictures on this chapter.</div>';
  const quests = c.quests.map(q => '<div class="cp-q' + (q.loop ? ' cp-loop' : '') + '" style="padding-left:' + (10 + Math.min(q.step, 8) * 18) + 'px" onclick="openQuestPage(\'' + esc(q.id) + '\')">' +
      '<span class="cp-step" title="Step ' + (q.step + 1) + ': ' + (q.step ? 'at least ' + q.step + ' quest' + (q.step > 1 ? 's' : '') + ' in this chapter must be done before it' : 'nothing in this chapter comes before it') + '">' + (q.step + 1) + '</span>' +
      '<span class="q-row-ico">' + _qIconHtml(q.icon, 20) + '</span>' +
      '<span class="cp-q-title">' + esc(q.title) + (q.auto_title ? ' <small class="q-sub">(auto)</small>' : '') + '</span>' +
      ((q.after || []).length ? '<span class="q-sub cp-after">after ' + esc(q.after.slice(0, 2).join(', ') + (q.after.length > 2 ? ' +' + (q.after.length - 2) : '')) + '</span>' : '') +
      (q.entry ? '<span class="cp-tag" title="Needs a quest in another chapter: a way into this one">entry</span>' : '') +
      (q.optional ? '<span class="q-b-opt">optional</span>' : '') +
      (q.loop ? '<span class="cp-tag cp-bad" title="On a loop of lines: can\'t be ordered">loop</span>' : '') +
      Object.entries(q.problems).map(([kind, n]) => '<span class="cp-tag cp-warn">' + esc(_CP_KIND[kind] || kind) + (n > 1 ? ' ×' + n : '') + '</span>').join('') +
      '<span class="q-sp"></span><a class="cp-out" onclick="event.stopPropagation();cpMove(\'' + esc(q.id) + '\',\'\')" title="Take it out of this chapter: it keeps everything and waits, as a draft, for a chapter">take out</a>' +
    '</div>').join('');
  const checks = [
    k.dupes.length && '<div class="am-bad-t2">✖ Duplicate of ' + k.dupes.map(chLink).join(', ') + ': same title or mostly the same items. Keep one.</div>',
    k.loops.length && '<div>⚠ Loop: it needs ' + k.loops.map(chLink).join(', ') + ', which needs it back.</div>',
    k.suggest.length && '<div>⚠ It asks for ' + esc(c.driver_name || 'an item') + ', but nothing makes the player finish ' + k.suggest.map(chLink).join(' or ') + ' first. Link it off one of those.</div>',
    k.repeats && '<div>⚠ ' + k.repeats + ' quest' + (k.repeats > 1 ? 's' : '') + ' ask for exactly what a quest in another chapter does (see the Quests tab).</div>',
    ...Object.entries(k.untaught.reduce((g, e) => { (g[e.station_names.join(' and ')] ||= []).push(e); return g; }, {})).map(([st, es]) =>
      '<div>⚠ Assigned before any quest shows a ' + esc(st) + ': ' + es.map(e => '<a onclick="openQuestPage(\'' + esc(e.quest) + '\')">' + esc(e.name) + '</a>').join(', ') + '.</div>'),
    ...k.early.map(e => '<div>⚠ <a onclick="openQuestPage(\'' + esc(e.quest) + '\')">' + esc(e.name) + '</a> is asked for before ' + esc(e.gate_name) + ' is taught on the way here.</div>'),
    !c.quests.length && '<div class="am-bad-t2">✖ No quests: it would ship as an empty page. Add quests (Quests tab), or delete it.</div>',
    over && '<div>⚠ ' + c.quests.length + ' quests: more than your limit of ' + cpLimit() + '. Split it, or move some to another chapter, so it stays easy to read.</div>',
    k.unreachable.length && '<div>⚠ Can\'t trace how to make: ' + k.unreachable.map(u => '<a onclick="goItem(\'' + esc(u.item) + '\')">' + esc(u.name) + '</a>').join(', ') + '.</div>',
  ].filter(Boolean);
  document.getElementById('cp-top').innerHTML =
    '<div class="qp-crumbs"><a onclick="qTab(\'map\')">Chapters map</a> › ' + (c.group ? esc(c.group) + ' › ' : '') + '<b>' + esc(c.title) + '</b></div>' +
    '<div class="qp-head"><span class="q-d-ico">' + _qIconHtml(c.icon, 48) + '</span><div><div class="qp-title">' + esc(c.title) + '</div>' +
      '<div class="q-badges"><span class="age-pill" style="--lane:' + amColorFor(c.path) + '">' + esc(c.path_name) + '</span><span>' + esc(c.age_name) + '</span>' +
      (c.group ? '<span title="Its section in the quest book">' + esc(c.group) + '</span>' : '') + (c.opener ? '<span class="cp-tag" style="border-color:#d9a441;color:#d9a441">opens its age</span>' : '') +
      '<span class="q-b-id" title="chapter file">' + esc(c.filename) + '</span></div></div><span class="q-sp"></span>' +
      '<button class="btn-sm" onclick="cpTab(\'settings\')" title="Name, icon, chapter group and order">Settings</button> ' +
      '<button class="btn-sm" onclick="chDelete(\'' + esc(c.id) + '\',' + (c.new ? 1 : 0) + ',' + c.quests.length + ')" title="' + (c.new ? 'Made here: it is forgotten' : 'From the game: export removes its file') + '. Its quests move to No chapter yet.">Delete chapter</button> ' +
      '<button class="btn-sm" onclick="cpLayout(\'' + esc(c.id) + '\')">Lay out its quests</button></div>' +
    (nChecks2 ? '<div class="qp-probs"><div>⚠ ' + nChecks2 + ' thing' + (nChecks2 > 1 ? 's' : '') + ' to check' + (problemQuests ? ', and ' + problemQuests + ' of its ' + c.quests.length + ' quests have problems' : '') + '. <a onclick="cpTab(\'checks\')">See them ›</a></div></div>'
            : '<div class="qp-good">✓ Nothing to fix in this chapter.</div>') +
    '<div class="mp-tabs cp-tabs">' + tabs.map(t => '<a class="mp-tab' + (t[0] === _cpTab ? ' on' : '') + '" data-t="' + t[0] + '" onclick="cpTab(\'' + t[0] + '\')">' + t[1] +
      (t[2] !== undefined ? ' <span class="mf-note">' + t[2] + '</span>' : '') + '</a>').join('') + '</div>';
  box.innerHTML =
    '<div class="cp-pane" data-t="ov">' +
      '<div class="cp-stats">' + [[c.quests.length, 'quests'], [c.drafts, 'drafts'], [c.quests.filter(q => q.entry).length, 'ways in'], [c.mods.length, 'mods'],
        [c.needs.length, 'chapters before'], [c.needed_by.length, 'chapters after'], [nChecks2, 'to check']].map(([n, l]) => '<div class="cp-stat"><b>' + n + '</b><span>' + l + '</span></div>').join('') + '</div>' +
      '<h4>Notes</h4><textarea id="cp-notes" class="cp-notes" placeholder="Your notes on this chapter: what it is for, what is left to do. Kept with the pack\'s edits, never exported." onchange="cpNotes(this.value)">' + esc(c.notes || '') + '</textarea>' +
      '<div class="q-sub" id="cp-notes-saved"></div>' +
      '<h4>Where it sits</h4>' +
      '<div class="qp-line">In <b>' + esc(c.age_name) + '</b> because ' + (c.why === 'needs' ? 'a chapter it needs is there' : (c.driver_name ? 'it asks for <a onclick="goItem(\'' + esc(c.driver) + '\')">' + esc(c.driver_name) + '</a>' : 'nothing it asks for needs more')) + '.</div>' +
      '<div class="qp-line">Needs done first: ' + (c.needs.length ? c.needs.map(chLink).join(', ') + (rt ? ' <span class="q-sub">(' + esc(rt) + ')</span>' : '') : 'nothing, it can be started from the beginning') + '</div>' +
      '<div class="qp-line">Opens next: ' + (c.needed_by.length ? c.needed_by.map(chLink).join(', ') : 'no other chapter') + '</div>' +
      '<h4>Pictures</h4><div class="cp-arts">' + art + '</div>' +
      '<div class="q-sub">' + c.quests.length + ' quests' + (over ? ' <span class="cp-tag cp-warn">over the limit</span>' : '') + (c.progression_mode ? ' · progression ' + esc(c.progression_mode) : '') +
        ' · limit <input type="number" min="1" value="' + cpLimit() + '" style="width:56px" onchange="cpSetLimit(this.value)" title="Most quests a chapter should hold: your rule, kept in this browser"></div></div>' +
    '<div class="cp-pane" data-t="mods">' + cpMods(c) + '</div>' +
    '<div class="cp-pane" data-t="settings">' + cpSettings(c) + '</div>' +
    '<div class="cp-pane" data-t="quests"><div class="cp-add"><button class="btn-sm qb-pri" onclick="cpAddOpen()">+ Add quests to this chapter</button> ' +
      '<button class="btn-sm" onclick="qbNew(\'' + esc(c.id) + '\')">+ New quest here</button><div id="cp-add-box"></div></div><div class="q-sub" style="margin-bottom:6px">In the order a player can do them. The number is its step: 1 needs nothing else in this chapter; 3 means a chain of two quests here comes first. Each step is indented one more, and "after" names what it waits for. Click one for its page.</div>' + quests + '</div>' +
    '<div class="cp-pane" data-t="checks">' + (checks.length ? checks.map(x => '<div class="qp-check">' + x + '</div>').join('') : '<div class="qp-good">✓ No problems.</div>') + '</div>';
  cpTab(_cpTab);
}
