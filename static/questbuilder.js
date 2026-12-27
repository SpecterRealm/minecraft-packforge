// The quest page, as the quest builder (PF-74, layout A): build and edit one quest.
// Every edit is saved into the pack's draft (quests/draft.py), never into the pack's files; Live shows the files
// as they are, Changes lists what export would change. Checks come from the server (quests/checks.py and the
// ages map, which reads the draft) and sit below the work.
'use strict';

const QB = { id: null, d: null, view: 'draft', tab: 'tasks', ed: null, saving: null, relies: null };

const QB_TASKS = [
  ['Things to have', [['item', 'Item', 'Have or hand in an item, or anything a filter matches', 't-item'],
    ['fluid', 'Fluid', 'Hand in a fluid', 't-item'], ['forge_energy', 'Energy (FE)', 'Hand in Forge Energy', 't-item'],
    ['xp', 'XP', 'Spend experience', 't-item']]],
  ['Things to do', [['checkmark', 'Checkmark', 'The player ticks it', 't-do'], ['kill', 'Kill', 'Kill a number of a mob', 't-do'],
    ['observation', 'Look at', 'Look at a block or entity', 't-do'], ['interaction', 'Interact', 'Right-click an entity or block', 't-do'],
    ['stat', 'Statistic', 'Reach a value on a statistic', 't-do']]],
  ['Places', [['dimension', 'Dimension', 'Go to a dimension', 't-place'], ['biome', 'Biome', 'Stand in a biome', 't-place'],
    ['structure', 'Structure', 'Find a structure', 't-place'], ['location', 'Location', 'Reach an area', 't-place']]],
  ['Progress', [['advancement', 'Advancement', 'Earn an advancement', 't-prog'], ['gamestage', 'Game stage', 'Have a game stage', 't-prog'],
    ['custom', 'Custom', 'Done by a script', 't-prog']]],
  ['Other mods', [['botania_mana', 'Mana', 'Botania', 't-mod'], ['emc', 'EMC', 'ProjectE', 't-mod'], ['buildcraft_mj', 'MJ', 'BuildCraft', 't-mod'],
    ['tech_reborn_energy', 'TR energy', 'Tech Reborn', 't-mod'], ['npc_dialog', 'NPC dialog', 'Custom NPCs', 't-mod'],
    ['npc_faction', 'NPC faction', 'Custom NPCs', 't-mod'], ['npc_quest', 'NPC quest', 'Custom NPCs', 't-mod']]]];
const QB_TYPE = Object.fromEntries(QB_TASKS.flatMap(([, ts]) => ts.map(t => [t[0], t])));
const QB_REWARDS = [['item', 'Item'], ['xp', 'XP'], ['xp_levels', 'XP levels'], ['choice', 'Choose one'], ['random', 'Random one'],
  ['loot', 'Loot crate'], ['all_table', 'Whole reward table'], ['command', 'Command'], ['advancement', 'Advancement'], ['toast', 'Toast'],
  ['gamestage', 'Game stage'], ['currency', 'Currency'], ['custom', 'Custom']];
const QB_FORMS = [['item', 'This item', 'item'], ['item_tag', 'Any item in a tag', 'tag'], ['mod', 'Any item from a mod', 'mod'],
  ['or', 'Any of these', ''], ['and', 'All of these', ''], ['not', 'Not this', ''], ['only_one', 'Exactly one of these', ''],
  ['block', 'Any placeable block', ''], ['component', 'Item data matches', 'snbt'], ['durability', 'Durability', 'range'],
  ['food_value', 'Food value', 'range'], ['stack_size', 'Stack size', 'range'], ['max_stack_size', 'Max stack size', 'range'],
  ['custom', 'Custom (script)', 'text'], ['expression', 'Typed expression', 'text']];
const QB_COMPOUND = new Set(['and', 'or', 'not', 'only_one']);
const QB_SHAPES = ['', 'circle', 'square', 'rsquare', 'diamond', 'hexagon', 'octagon', 'pentagon', 'gear', 'heart', 'none'];
const QB_FIELD = { advancement: 'advancement', kill: 'entity', stat: 'stat', observation: 'to_observe', dimension: 'dimension',
  biome: 'biome', structure: 'structure', gamestage: 'stage' };
const QB_HINT = { advancement: 'minecraft:story/mine_stone', kill: 'minecraft:zombie', stat: 'minecraft:deaths', observation: 'create:deployer',
  dimension: 'minecraft:the_nether', biome: 'minecraft:plains', structure: 'minecraft:village_plains', gamestage: 'stage_name' };
const QB_VALUE = new Set(['kill', 'stat', 'fluid', 'forge_energy', 'xp', 'botania_mana', 'emc', 'buildcraft_mj', 'tech_reborn_energy']);
const QB_FILTER = 'ftbfiltersystem:smart_filter';
// task fields that name something the pack has: suggestions come from /api/quests/choices
const QB_KIND_OF = { kill: 'entity', advancement: 'advancement', biome: 'biome', structure: 'structure', dimension: 'dimension',
  gamestage: 'stage', observation: 'observe' };

function openQuestPage(id) {
  if (decodeURIComponent((location.hash.match(/^#quest\/(.+)$/) || [])[1] || '') !== id) {
    location.hash = 'quest/' + encodeURIComponent(id);      // handleHash comes back here
    return;
  }
  goView('quest');
  setNavActive('nav-qlist');
  if (QB.id !== id) QB.tab = 'tasks';
  QB.id = id;
  qbLoad();
}

// New quest: a small form first. Nothing is made until Create; Cancel or Esc leaves the draft as it was.
// The chapter can wait: quests are built and kept in the draft first, and only export needs one.
// From an item's page (item = {id, name}) it starts with a task asking for that item, or a reward giving it.
async function qbNew(chapter, item, title) {
  qbNew.item = item || null;
  const chs = (await api('/api/quests/list')).chapters || [];
  document.getElementById('qb-new')?.remove();
  const el = document.createElement('div'); el.id = 'qb-new';
  el.innerHTML = '<div class="qb-modal" onclick="if(event.target===this)qbNewClose()"><div class="qb-dlg"><h3>New quest</h3><div class="qb-dlg-body">' +
    '<label class="qb-field"><span>Title</span><input id="qb-new-title" class="qb-wide" placeholder="What the player sees" value="' + esc(item ? item.name : title || '') + '" onkeydown="if(event.key===\'Enter\')qbNewSave()"></label>' +
    (item ? '<label class="qb-field"><span>Starts with</span><select id="qb-new-role" class="qb-kind"><option value="task">A task: get or hand in ' + esc(item.name) + '</option>' +
      '<option value="reward">A reward: gives ' + esc(item.name) + '</option></select></label>' : '') +
    '<label class="qb-field"><span>Chapter <span class="q-sub">(optional: pick it later)</span></span><select id="qb-new-ch" class="qb-kind"><option value="">No chapter yet</option>' +
      chs.map(c => '<option value="' + esc(c.id) + '"' + (c.id === chapter ? ' selected' : '') + '>' + esc(c.group) + ' › ' + esc(c.title) + '</option>').join('') + '</select></label>' +
    '<div class="q-sub">Tasks, rewards and settings come next, on the quest page. A quest with no chapter stays in the draft and is listed under “No chapter yet” on the Quests page; it only needs one before export.</div></div>' +
    '<div class="qb-dlg-foot"><span class="q-sp"></span><button class="btn-sm" onclick="qbNewClose()">Cancel</button><button class="btn-sm qb-pri" onclick="qbNewSave()">Create</button></div></div></div>';
  document.body.appendChild(el); document.getElementById('qb-new-title').focus();
}
function qbNewClose() { document.getElementById('qb-new')?.remove(); }
async function qbNewSave() {
  const title = document.getElementById('qb-new-title').value.trim(), chapter = document.getElementById('qb-new-ch').value;
  if (!title) { document.getElementById('qb-new-title').focus(); return; }
  const role = (document.getElementById('qb-new-role') || {}).value;
  const d = await post('/api/quests/new', { chapter, title, ...(qbNew.item ? { item: qbNew.item.id, role } : {}) });
  if (d.error) { alert(d.error); return; }
  qbNewClose(); QB.tab = 'tasks'; QB.view = 'draft';
  openQuestPage(d.id);
}
document.addEventListener('keydown', e => { if (e.key === 'Escape' && document.getElementById('qb-new')) qbNewClose(); });

async function qbLoad() {
  const box = document.getElementById('quest-page');
  try { QB.d = await api('/api/quests/edit/' + encodeURIComponent(QB.id) + '?view=' + QB.view); }
  catch (e) { box.innerHTML = '<div class="loading">No such quest' + (QB.view === 'live' ? ' in the pack yet: it only exists in the draft.' : '.') + '</div>'; return; }
  QB.relies = null;
  qbRender();
}

/* ---------- saving: each edit goes to the draft ---------- */
const qbQ = () => QB.d.quest;
function qbSave(now) {
  clearTimeout(QB.saving);
  const go = async () => {
    const st = document.getElementById('qb-saved'); if (st) st.textContent = 'Saving…';
    const d = await post('/api/quests/edit/' + encodeURIComponent(QB.id), { quest: QB.d.quest, text: QB.d.text, chapter: QB.d.chapter });
    if (d.error) { if (st) st.textContent = '⚠ ' + d.error; return; }
    QB.d = d; QB.relies = null; qbRender();
  };
  if (now) go(); else { QB.saving = setTimeout(go, 500); qbRenderChecksPending(); }
}
function qbSet(fn) { fn(QB.d); qbSave(true); }
function qbText(k, v) { QB.d.text[k] = v; qbSave(true); }
async function qbIds(n) { return (await post('/api/quests/ids', { n })).ids; }

/* ---------- the editor popup: every setting of one task, reward or need; Save puts it in the list ---------- */
// QB.ed = {list: 'tasks'|'rewards'|'dependencies', i (-1 = new), obj, filter, tree, info, pick}
// One form, no steps: the Kind drop-down comes first and the fields under it follow from what is picked.
const QB_LIST = { tasks: ['task', 'Add a task'], rewards: ['reward', 'Add a reward'], dependencies: ['quest it needs', 'Needs another quest'] };
const qbClone = o => JSON.parse(JSON.stringify(o));
function qbBlank(list, type) {
  const o = { type };
  if (type === 'item') o.item = { count: 1, id: '' };
  if (list === 'tasks') { if (QB_FIELD[type]) o[QB_FIELD[type]] = ''; if (QB_VALUE.has(type)) o.value = 1; }
  if (list === 'rewards') { if (type === 'xp') o.xp = 100; if (type === 'xp_levels') o.xp_levels = 1; if (type === 'command') o.command = ''; }
  return o;
}
function qbEdOpen(list, i) {
  if (qbRO()) return;
  const ed = { list, i, filter: false };
  if (i < 0 && list !== 'dependencies') ed.obj = qbBlank(list, list === 'tasks' ? 'item' : (QB_REWARDS[0] || ['item'])[0]);
  if (i >= 0 && list !== 'dependencies') {
    ed.obj = qbClone(qbQ()[list][i]);
    if (ed.obj.item && ed.obj.item.id === QB_FILTER) {
      const info = QB.d.filters[ed.obj.id] || {};
      ed.filter = true; ed.info = qbClone(info); ed.tree = qbClone(info.tree || { form: 'item_tag', arg: '' });
    }
  }
  if (list === 'dependencies') { ed.pick = i >= 0 ? qbQ().dependencies[i] : ''; ed.q = ''; }
  QB.ed = ed; qbEdRender();
}
function qbEdType(type) {
  // a new kind keeps the title the person already typed
  const title = QB.ed.obj && QB.ed.obj.title, id = QB.ed.obj && QB.ed.obj.id;
  QB.ed.obj = qbBlank(QB.ed.list, type); if (title) QB.ed.obj.title = title; if (id) QB.ed.obj.id = id;
  QB.ed.filter = false; qbEdRender();
}
function qbKindField() {
  // the Kind drop-down: every task type in its group (or every reward), with what the picked one does underneath
  const ed = QB.ed, o = ed.obj, isT = ed.list === 'tasks';
  const known = isT ? QB_TASKS.some(([, l]) => l.some(t => t[0] === o.type)) : QB_REWARDS.some(r => r[0] === o.type);
  const opts = (isT ? QB_TASKS.map(([g, l]) => '<optgroup label="' + esc(g) + '">' + l.map(t => '<option value="' + t[0] + '"' + (t[0] === o.type ? ' selected' : '') + '>' + esc(t[1]) + '</option>').join('') + '</optgroup>').join('')
    : QB_REWARDS.map(r => '<option value="' + r[0] + '"' + (r[0] === o.type ? ' selected' : '') + '>' + esc(r[1]) + '</option>').join(''))
    + (known ? '' : '<option value="' + esc(o.type) + '" selected>' + esc(o.type) + '</option>');
  const about = isT ? ((QB_TYPE[o.type] || [])[2] || '') : '';
  return '<label class="qb-field"><span>Kind</span><select class="qb-kind" onchange="qbEdType(this.value)">' + opts + '</select>' + (about ? '<div class="q-sub">' + esc(about) + '</div>' : '') + '</label>';
}
function qbEdClose() { QB.ed = null; document.getElementById('qb-ed')?.remove(); }
async function qbEdSave() {
  const ed = QB.ed, q = qbQ();
  if (ed.list === 'dependencies') {
    if (!ed.pick) return;
    const deps = q.dependencies = [...(q.dependencies || [])];
    if (ed.i < 0) { if (!deps.includes(ed.pick)) deps.push(ed.pick); } else deps[ed.i] = ed.pick;
  } else {
    const o = ed.obj;
    if (!o.id) o.id = (await qbIds(1))[0];
    if (ed.filter) {
      o.item = { ...o.item, id: QB_FILTER, components: { ...(o.item.components || {}), 'ftbfiltersystem:filter': (ed.info || {}).text || '' } };
      QB.d.filters[o.id] = ed.info;
    } else if (o.item && o.item.components) delete o.item.components['ftbfiltersystem:filter'];
    const arr = q[ed.list] = [...(q[ed.list] || [])];
    if (ed.i < 0) arr.push(o); else arr[ed.i] = o;
  }
  qbEdClose(); qbSave(true);
}
function qbEdDelete() { const ed = QB.ed; qbEdClose(); qbDel(ed.list, ed.i); }
document.addEventListener('keydown', e => { if (e.key === 'Escape' && QB.ed) qbEdClose(); });

// filters inside the popup: the tree is a working copy; the server says it in words and counts what it accepts
function qbFltAt(tree, path) { let n = tree; for (const k of path) n = n.kids[k]; return n; }
async function qbEfChange(fn) {
  const tree = qbClone(QB.ed.tree); fn(tree); QB.ed.tree = tree;
  QB.ed.info = await post('/api/quests/filter', { tree }); qbEdRender();
}
function qbEfForm(path, form) {
  qbEfChange(tree => { const n = qbFltAt(tree, path); n.form = form;
    if (QB_COMPOUND.has(form)) { n.kids = n.kids || [{ form: 'item', arg: n.arg || '' }]; delete n.arg; } else { n.arg = n.arg || ''; delete n.kids; } });
}
function qbEfArg(path, v) { qbEfChange(tree => { qbFltAt(tree, path).arg = v; }); }
function qbEfAdd(path) { qbEfChange(tree => { qbFltAt(tree, path).kids.push({ form: 'item', arg: '' }); }); }
function qbEfDel(path) { qbEfChange(tree => { qbFltAt(tree, path.slice(0, -1)).kids.splice(path[path.length - 1], 1); }); }
function qbEdToFilter() {
  const was = QB.ed.obj.item.id; QB.ed.filter = true;
  QB.ed.tree = was ? { form: 'item', arg: was } : { form: 'item_tag', arg: '' };
  qbEfChange(() => {});
}
function qbEdToItem() { const t = QB.ed.tree || {}; QB.ed.filter = false; QB.ed.obj.item.id = t.form === 'item' ? t.arg : ''; qbEdRender(); }

/* ---------- choice fields: type to narrow, or open the list and click one ---------- */
// best match first: the exact name, then names that start with what was typed, then the rest; vanilla first on a tie
function qbRank(q, name, id) {
  q = q.trim().toLowerCase(); const n = (name || '').toLowerCase(), path = (id || '').split(':').pop();
  return (n === q || path === q ? 0 : n.startsWith(q) || path.startsWith(q) ? 1 : n.split(' ').some(w => w.startsWith(q)) ? 2 : 3) * 2 + ((id || '').startsWith('minecraft:') ? 0 : 1);
}
const QB_CH = {};
async function qbChoices(kind) { if (!QB_CH[kind]) QB_CH[kind] = (await api('/api/quests/choices?kind=' + kind)).choices; return QB_CH[kind]; }
function qbChoiceField(kind, field, v, hint) {
  return '<div class="qb-choice" data-kind="' + kind + '" data-field="' + field + '"><input class="qb-wide" autocomplete="off" value="' + esc(v || '') + '" placeholder="type to search, e.g. ' + esc(hint || '') + '"' +
    ' oninput="QB.ed.obj[this.parentElement.dataset.field]=this.value;qbChoiceList(this)" onfocus="qbChoiceList(this)"><div class="qb-clist"></div></div>';
}
async function qbChoiceList(inp) {
  const box = inp.parentElement, list = await qbChoices(box.dataset.kind), ent = box.dataset.kind === 'entity';
  const words = inp.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  let hits = list.filter(c => words.every(w => (c.name + ' ' + c.id).toLowerCase().includes(w)));
  if (!words.length) hits = hits.slice().sort((a, b) => (b.used > 0) - (a.used > 0));          // the book's own first
  else { const q = inp.value; hits = hits.slice().sort((a, b) => qbRank(q, a.name, a.id) - qbRank(q, b.name, b.id) || (b.used > 0) - (a.used > 0)); }
  const out = box.querySelector('.qb-clist'); if (!out) return;
  out.innerHTML = '<div class="q-sub qb-chead">' + (list.length ? hits.length + ' of ' + list.length + (words.length ? ' match' : ': type to narrow, or pick one') : 'Nothing captured for this pack: type the id') + '</div>' +
    hits.slice(0, 60).map(c => '<div class="qb-copt" data-id="' + esc(c.id) + '" onmousedown="event.preventDefault();qbChoicePick(this)">' +
      (ent ? _craftImg(c.id + '_spawn_egg', 18) : '') + '<b>' + esc(c.name) + '</b> <span class="q-sub">' + esc(c.id) + '</span>' +
      (c.used ? '<span class="cat-pill sm" style="--c:#4fbf8a">in ' + c.used + ' quest' + (c.used === 1 ? '' : 's') + '</span>' : '') + '</div>').join('') +
    (hits.length > 60 ? '<div class="q-sub qb-chead">' + (hits.length - 60) + ' more: keep typing</div>' : '');
}
function qbChoicePick(el) {
  const box = el.closest('.qb-choice'), inp = box.querySelector('input');
  inp.value = el.dataset.id; QB.ed.obj[box.dataset.field] = el.dataset.id; box.querySelector('.qb-clist').innerHTML = '';
}
document.addEventListener('focusout', e => { const b = e.target.closest && e.target.closest('.qb-choice'); if (b) setTimeout(() => { const l = b.querySelector('.qb-clist'); if (l && !b.contains(document.activeElement)) l.innerHTML = ''; }, 150); });

/* ---------- item browser in the popup: a mod, a search, a page of icons; click one to pick it ---------- */
let qbMods = null, qbBrowseT = null;
async function qbBrowseToggle() {
  QB.ed.browse = QB.ed.browse ? null : { q: '', mod: '', page: 0, total: 0, items: [] };
  if (QB.ed.browse && !qbMods) qbMods = (await api('/api/mods')).mods.slice().sort((a, b) => a.name.localeCompare(b.name));
  qbEdRender(); if (QB.ed.browse) qbBrowseLoad();
}
async function qbBrowseLoad() {
  const b = QB.ed && QB.ed.browse; if (!b) return;
  const d = await api('/api/items?q=' + encodeURIComponent(b.q) + '&mod=' + encodeURIComponent(b.mod) + '&limit=40&offset=' + b.page * 40);
  b.items = d.items; b.total = d.total; qbBrowseDraw();
}
function qbBrowseSet(k, v) { const b = QB.ed.browse; b[k] = v; b.page = 0; clearTimeout(qbBrowseT); qbBrowseT = setTimeout(qbBrowseLoad, k === 'q' ? 200 : 0); }
function qbBrowsePage(step) { const b = QB.ed.browse, n = Math.max(1, Math.ceil(b.total / 40)); b.page = ((b.page + step) % n + n) % n; qbBrowseLoad(); }
function qbBrowseDraw() {
  const b = QB.ed.browse, el = document.getElementById('qb-bgrid'); if (!el) return;
  const n = Math.max(1, Math.ceil(b.total / 40));
  el.innerHTML = '<div class="qb-bgrid">' + (b.items.map(it => '<a title="' + esc(it.name) + '\n' + esc(it.id) + '" data-name="' + esc(it.name) + '" onclick="qbPick(\'e\',\'' + esc(it.id) + '\',this.dataset.name)">' + _craftImg(it.id, 32) + '</a>').join('') || '<span class="q-sub">No items.</span>') + '</div>' +
    '<div class="cl-bar cl-foot"><span class="cl-pager">' + (n > 1 ? '<a class="mc-pg" onclick="qbBrowsePage(-1)">‹</a><span class="mf-note">page ' + (b.page + 1) + ' of ' + n + '</span><a class="mc-pg" onclick="qbBrowsePage(1)">›</a>' : '') +
    '<span class="mf-note">' + b.total + ' items</span></span></div>';
}
function qbBrowseBox() {
  const b = QB.ed.browse;
  return '<div class="qb-browse"><div class="cl-bar"><select onchange="qbBrowseSet(\'mod\',this.value)"><option value="">Every mod</option>' +
    (qbMods || []).map(m => '<option value="' + esc(m.id) + '"' + (m.id === b.mod ? ' selected' : '') + '>' + esc(m.name) + ' (' + m.count + ')</option>').join('') + '</select>' +
    '<input class="cl-q" type="search" placeholder="Search items" value="' + esc(b.q) + '" oninput="qbBrowseSet(\'q\',this.value)"></div><div id="qb-bgrid"><div class="loading">Loading…</div></div></div>';
}

/* ---------- item search (popup and the icon field) ---------- */
let qbSearchT = null;
function qbSearch(key, q) {
  clearTimeout(qbSearchT);
  const box = document.querySelector('[data-qbsearch="' + key + '"]');
  if (!box) return;
  if (!q || q.length < 2) { box.querySelector('.qb-res')?.remove(); return; }
  qbSearchT = setTimeout(async () => {
    const d = await api('/api/items?q=' + encodeURIComponent(q) + '&limit=60');
    d.items = d.items.sort((a, b) => qbRank(q, a.name, a.id) - qbRank(q, b.name, b.id)).slice(0, 15);
    box.querySelector('.qb-res')?.remove();
    box.insertAdjacentHTML('beforeend', '<div class="qb-res">' + (d.items.map(it => '<div data-name="' + esc(it.name) + '" onclick="qbPick(\'' + key + '\',\'' + esc(it.id) + '\',this.dataset.name)">' +
      _craftImg(it.id, 18) + esc(it.name) + ' <span class="q-sub">' + esc(it.mod) + '</span></div>').join('') || '<div class="q-sub">no items</div>') + '</div>');
  }, 180);
}
function qbPick(key, id, name) {
  const [kind, ...path] = key.split('.');
  QB.d.names[id] = name || id;
  if (kind === 'e') { QB.ed.obj.item.id = id; QB.ed.browse = null; qbEdRender(); }
  else if (kind === 'ef') qbEfArg(path.map(Number), id);
  else if (kind === 'icon') { qbQ().icon = { id }; qbSave(true); }
}
// a link to a thing's own page that does not open the row's editor; items go to the item page, mobs to the mob page
function qbGo(kind, id, label) {
  return '<a class="qb-go" title="Open its page" onclick="event.stopPropagation();qbEdClose();location.hash=\'mc/t/' + kind + '/\'+encodeURIComponent(\'' + esc(id) + '\')">' + label + '</a>';
}
const QB_GO_KIND = { kill: 'entity_type', biome: 'worldgen/biome', structure: 'worldgen/structure', advancement: 'advancement' };
function qbItemField(key, id) {
  return '<span class="qb-search" data-qbsearch="' + key + '">' + (id ? _craftImg(id, 18) + ' <b>' + esc(QB.d.names[id] || id) + '</b> <span class="q-sub">' + esc(id) + '</span> ' + (key === 'icon' ? '' : qbGo('item', id, 'open its page ↗') + ' ') : '') +
    '<input placeholder="' + (id ? 'change…' : 'search items…') + '" oninput="qbSearch(\'' + key + '\',this.value)"></span>';
}
const qbRO = () => QB.view === 'live' || QB.d.state === 'removed';

function qbFilterEditor(n, path) {
  const p = JSON.stringify(path), f = QB_FORMS.find(x => x[0] === n.form) || [n.form, n.form, 'text'];
  let h = '<div class="qb-flt"><select onchange="qbEfForm(' + p + ',this.value)">' +
    QB_FORMS.map(x => '<option value="' + x[0] + '"' + (x[0] === n.form ? ' selected' : '') + '>' + x[1] + '</option>').join('') + '</select> ';
  if (f[2] === 'item') h += qbItemField('ef' + (path.length ? '.' + path.join('.') : ''), n.arg);
  else if (f[2]) h += '<input value="' + esc(n.arg || '') + '" placeholder="' + ({ tag: 'c:ingots/iron', mod: 'create', range: '>=10', snbt: '{...}', text: '' }[f[2]]) +
    '" onchange="qbEfArg(' + p + ',this.value)">';
  if (path.length) h += ' <button class="qb-trash" title="Take this part out" onclick="qbEfDel(' + p + ')">' + QB_TRASH + '</button>';
  if (n.kids) h += n.kids.map((k, j) => qbFilterEditor(k, [...path, j])).join('') + '<button class="btn-sm" onclick="qbEfAdd(' + p + ')">+ add</button>';
  return h + '</div>';
}
function qbEdBody() {
  const ed = QB.ed, o = ed.obj, isT = ed.list === 'tasks';
  const set = (k, num) => 'oninput="QB.ed.obj[\'' + k + '\']=' + (num ? '+this.value' : 'this.value') + '"';
  const field = (label, html) => '<label class="qb-field"><span>' + label + '</span>' + html + '</label>';
  let h = qbKindField();
  if (o.type === 'item') {
    h += field('How many', '<input type="number" min="1" value="' + (o.item.count ?? 1) + '" style="width:80px" oninput="QB.ed.obj.item.count=+this.value">');
    if (ed.filter) {
      const info = ed.info || {};
      h += field('Accepts', '<div class="qb-say">' + esc(info.say || '…') + (info.readable ? ' <span class="q-sub">(' + info.count + ' item' + (info.count === 1 ? '' : 's') + ')</span>'
        : ' <span class="qb-tag-warn">Pack Forge can\'t tell which items</span>') + '</div>' + qbFilterEditor(ed.tree, []) +
        '<div class="q-sub">Saved as <code>' + esc(info.text || '') + '</code> · <a onclick="qbEdToItem()">make it one item</a></div>');
    } else h += field('Item', qbItemField('e', o.item.id) + ' <button class="btn-sm" onclick="event.preventDefault();qbBrowseToggle()">' + (ed.browse ? 'Close the list' : 'Browse items') + '</button>' +
      (ed.browse ? qbBrowseBox() : '') + (isT ? '<div><a class="q-sub" onclick="qbEdToFilter()">or use a filter (any of a set)</a></div>' : ''));
  } else if (isT && QB_FIELD[o.type]) {
    if (QB_VALUE.has(o.type)) h += field('How many', '<input type="number" min="0" value="' + (o.value ?? 1) + '" style="width:100px" ' + set('value', 1) + '>');
    h += field((QB_TYPE[o.type] || [0, o.type])[1], QB_KIND_OF[o.type] ? qbChoiceField(QB_KIND_OF[o.type], QB_FIELD[o.type], o[QB_FIELD[o.type]], QB_HINT[o.type])
      : '<input value="' + esc(o[QB_FIELD[o.type]] || '') + '" placeholder="' + QB_HINT[o.type] + '" style="width:100%" ' + set(QB_FIELD[o.type]) + '>');
  } else if (isT && o.type === 'checkmark') h += '<div class="q-sub">The player ticks it when they\'ve read the quest. Nothing else to set.</div>';
  else if (isT && QB_VALUE.has(o.type)) h += field('How much', '<input type="number" min="0" value="' + (o.value ?? 1) + '" style="width:120px" ' + set('value', 1) + '>');
  else if (o.type === 'xp') h += field('XP points', '<input type="number" min="0" value="' + (o.xp ?? 0) + '" style="width:120px" ' + set('xp', 1) + '>');
  else if (o.type === 'xp_levels') h += field('Levels', '<input type="number" min="0" value="' + (o.xp_levels ?? 0) + '" style="width:80px" ' + set('xp_levels', 1) + '>');
  else if (o.type === 'command') h += field('Command', '<input value="' + esc(o.command || '') + '" placeholder="/say hello" style="width:100%" ' + set('command') + '>');
  else h += '<div class="q-sub">Pack Forge can\'t edit this type yet. Saving keeps it exactly as it is.</div>';
  if (isT) h += field('Title <span class="q-sub">(optional)</span>', '<input value="' + esc(o.title || '') + '" placeholder="(title from what it asks)" style="width:100%" oninput="if(this.value)QB.ed.obj.title=this.value;else delete QB.ed.obj.title">');
  return h;
}
function qbEdRender() {
  const ed = QB.ed; if (!ed) return;
  const [what] = QB_LIST[ed.list], isNew = ed.i < 0;
  let title, body;
  if (ed.list === 'dependencies') {
    title = isNew ? 'Needs another quest' : 'Change the quest it needs';
    const deps = qbQ().dependencies || [], q = (ed.q || '').toLowerCase();
    const opts = QB.d.quests.filter(x => x.id !== QB.id && (x.id === ed.pick || !deps.includes(x.id)) && (!q || (x.title + ' ' + x.chapter).toLowerCase().includes(q))).slice(0, 60);
    body = '<input id="qb-ed-q" placeholder="search quests…" style="width:100%" value="' + esc(ed.q || '') + '" oninput="QB.ed.q=this.value;qbEdRender()">' +
      '<div class="qb-pick qb-rows">' + (opts.map(x => '<div class="qb-row' + (x.id === ed.pick ? ' on' : '') + '" onclick="QB.ed.pick=\'' + esc(x.id) + '\';qbEdRender()"><span class="qb-grow">' +
        esc(x.title) + '</span><span class="q-sub">' + esc(x.chapter || '') + '</span></div>').join('') || '<div class="q-sub">No quests match.</div>') + '</div>';
  } else {
    title = (isNew ? 'New ' : 'Edit ') + what + (ed.filter ? ' <span class="qb-pill">Filter</span>' : '');
    body = qbEdBody();
  }
  const canSave = ed.list !== 'dependencies' || ed.pick;
  const html = '<div class="qb-modal" onclick="if(event.target===this)qbEdClose()"><div class="qb-dlg"><h3>' + title + '</h3><div class="qb-dlg-body">' + body + '</div>' +
    '<div class="qb-dlg-foot">' + (isNew ? '' : '<button class="qb-trash" title="Take it out" onclick="qbEdDelete()">' + QB_TRASH + '</button>') + '<span class="q-sp"></span>' +
    '<button class="btn-sm" onclick="qbEdClose()">Cancel</button><button class="btn-sm qb-pri" ' + (canSave ? '' : 'disabled') + ' onclick="qbEdSave()">' + (isNew ? 'Add' : 'Save') + '</button></div></div></div>';
  let el = document.getElementById('qb-ed');
  const focus = document.activeElement && document.activeElement.id;
  if (!el) { el = document.createElement('div'); el.id = 'qb-ed'; document.body.appendChild(el); }
  el.innerHTML = html;
  if (ed.browse && ed.browse.items.length) qbBrowseDraw();
  if (focus === 'qb-ed-q') { const i = document.getElementById('qb-ed-q'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
}

/* ---------- lists: summary rows you click to edit, drag to reorder, a trash can, and an add row below ---------- */
const QB_TRASH = '<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path fill="currentColor" d="M6 1h4l.5 1H14v1.5H2V2h3.5L6 1zm-2.5 3.5h9l-.7 9.6c-.05.8-.7 1.4-1.5 1.4H5.7c-.8 0-1.45-.6-1.5-1.4l-.7-9.6zM6.2 6v7.5h1.1V6H6.2zm2.5 0v7.5h1.1V6H8.7z"/></svg>';
function qbDel(list, i) { qbQ()[list].splice(i, 1); qbSave(true); }
let qbDragFrom = null;
function qbDragStart(e, list, i) { qbDragFrom = { list, i }; e.dataTransfer.effectAllowed = 'move'; e.currentTarget.classList.add('qb-dragging'); }
function qbDragOver(e, list) { if (qbDragFrom && qbDragFrom.list === list) { e.preventDefault(); e.currentTarget.classList.add('qb-dropat'); } }
function qbDragLeave(e) { e.currentTarget.classList.remove('qb-dropat'); }
function qbDragDrop(e, list, to) {
  e.preventDefault(); const f = qbDragFrom; qbDragFrom = null;
  if (!f || f.list !== list || f.i === to) { qbRender(); return; }
  const arr = qbQ()[list], [m] = arr.splice(f.i, 1); arr.splice(to, 0, m); qbSave(true);
}
function qbRow(list, i, inner, open) {
  const ro = qbRO();
  return '<div class="qb-row' + (ro ? '' : ' qb-click') + '"' + (ro ? '' : ' draggable="true" ondragstart="qbDragStart(event,\'' + list + '\',' + i + ')" ondragend="qbRender()"' +
    ' ondragover="qbDragOver(event,\'' + list + '\')" ondragleave="qbDragLeave(event)" ondrop="qbDragDrop(event,\'' + list + '\',' + i + ')"' +
    ' onclick="' + (open || 'qbEdOpen(\'' + list + '\',' + i + ')') + '"') + '>' +
    (ro ? '' : '<span class="qb-handle" title="Drag to reorder">⋮⋮</span>') + inner +
    (ro ? '' : '<button class="qb-trash" title="Take it out" onclick="event.stopPropagation();qbDel(\'' + list + '\',' + i + ')">' + QB_TRASH + '</button>') + '</div>';
}
function qbAddRow(list) { return qbRO() ? '' : '<div class="qb-addrow" onclick="qbEdOpen(\'' + list + '\',-1)">＋ ' + QB_LIST[list][1] + '</div>'; }
function qbTaskSummary(t) {
  const n = QB.d.names;
  if (t.item && t.item.id === QB_FILTER) { const info = QB.d.filters[t.id] || {};
    return '× ' + (t.item.count ?? 1) + ' of ' + esc(info.say || 'a filter') + (info.readable ? ' <span class="q-sub">(' + info.count + ' items)</span>' : ' <span class="qb-tag-warn">can\'t tell which items</span>'); }
  if (t.type === 'item') return t.item.id ? '× ' + (t.item.count ?? 1) + ' ' + qbGo('item', t.item.id, _craftImg(t.item.id, 18) + ' <b>' + esc(n[t.item.id] || t.item.id) + '</b>') : '<span class="qb-tag-warn">no item picked</span>';
  if (QB_FIELD[t.type]) { const v = t[QB_FIELD[t.type]]; return (QB_VALUE.has(t.type) ? '× ' + (t.value ?? 1) + ' ' : '') + (v ? (QB_GO_KIND[t.type] ? qbGo(QB_GO_KIND[t.type], v, '<code>' + esc(v) + '</code>') : '<code>' + esc(v) + '</code>') : '<span class="qb-tag-warn">nothing set</span>'); }
  if (t.type === 'checkmark') return '<span class="q-sub">the player ticks it</span>';
  if (QB_VALUE.has(t.type)) return '× ' + (t.value ?? 1);
  return '<span class="q-sub">' + esc((QB_TYPE[t.type] || [0, 0, t.type])[2]) + '</span>';
}
function qbTasks() {
  const ts = qbQ().tasks || [];
  return '<div class="qb-card"><h4>Asks for <span class="q-sub">(' + ts.length + ')</span></h4><div class="qb-rows">' +
    ts.map((t, i) => { const ty = QB_TYPE[t.type] || [t.type, t.type, '', 't-mod'], isF = t.item && t.item.id === QB_FILTER;
      return qbRow('tasks', i, '<span class="qb-pill ' + ty[3] + '">' + esc(isF ? 'Filter' : ty[1]) + '</span><div class="qb-grow"><div class="qb-line">' + qbTaskSummary(t) + '</div>' +
        (t.title ? '<div class="q-sub">' + esc(t.title) + '</div>' : '') + '</div>'); }).join('') +
    '</div>' + (ts.length ? '' : '<div class="q-sub qb-empty">Nothing yet: an item, a filter, an advancement, a checkmark…</div>') + qbAddRow('tasks') + '</div>';
}
function qbRewards() {
  const rs = qbQ().rewards || [], n = QB.d.names;
  return '<div class="qb-card"><h4>Gives <span class="q-sub">(' + rs.length + ')</span></h4><div class="qb-rows">' +
    rs.map((r, i) => {
      const body = r.type === 'item' ? (r.item && r.item.id ? '× ' + (r.item.count ?? 1) + ' ' + qbGo('item', r.item.id, _craftImg(r.item.id, 18) + ' <b>' + esc(n[r.item.id] || r.item.id) + '</b>') : '<span class="qb-tag-warn">no item picked</span>')
        : r.type === 'xp' ? (r.xp ?? 0) + ' XP' : r.type === 'xp_levels' ? (r.xp_levels ?? 0) + ' levels' : r.type === 'command' ? '<code>' + esc(r.command || '') + '</code>' : '<span class="q-sub">kept as it is</span>';
      return qbRow('rewards', i, '<span class="qb-pill">' + esc((QB_REWARDS.find(x => x[0] === r.type) || [0, r.type])[1]) + '</span><div class="qb-grow qb-line">' + body + '</div>');
    }).join('') + '</div>' + (rs.length ? '' : '<div class="q-sub qb-empty">No rewards.</div>') + qbAddRow('rewards') + '</div>';
}
function qbLines() {
  const q = qbQ(), d = QB.d, ro = qbRO(), deps = q.dependencies || [];
  const req = /^one_/.test(q.dependency_requirement || '') ? 'one' : 'all';
  const byId = Object.fromEntries(d.needs.map(n => [n.id, n]));
  return '<div class="qb-card"><h4>Needs first <span class="q-sub">(' + deps.length + ')</span></h4>' +
    (deps.length > 1 ? '<div class="qb-line" style="margin-bottom:6px">Opens when <select ' + (ro ? 'disabled' : '') +
      ' onchange="const v=this.value;qbSet(d=>{if(v===\'one\')d.quest.dependency_requirement=\'one_completed\';else delete d.quest.dependency_requirement})">' +
      '<option value="all"' + (req === 'all' ? ' selected' : '') + '>all of these are done</option><option value="one"' + (req === 'one' ? ' selected' : '') + '>any one is done</option></select></div>' : '') +
    '<div class="qb-rows">' + deps.map((id, k) => { const n = byId[id] || { id, title: id, chapter: 'not found' };
      return qbRow('dependencies', k, '<span class="qb-grow">' + esc(n.title) + '</span><span class="q-sub">' + esc(n.chapter) + '</span>' +
        '<a class="btn-sm" title="Open that quest" onclick="event.stopPropagation();openQuestPage(\'' + esc(id) + '\')">open ›</a>'); }).join('') + '</div>' +
    (deps.length ? '' : '<div class="q-sub qb-empty">Nothing: it can start its chapter.</div>') + qbAddRow('dependencies') +
    '<h4 style="margin-top:14px">Opens <span class="q-sub">(worked out from the quests that need this one)</span></h4><div class="qb-rows">' +
    (d.opens.map(n => '<div class="qb-row qb-click" onclick="openQuestPage(\'' + esc(n.id) + '\')"><span class="qb-grow">' + esc(n.title) + '</span><span class="q-sub">' + esc(n.chapter) + '</span></div>').join('') ||
      '<div class="q-sub">Nothing needs it yet.</div>') + '</div></div>';
}

// Every setting the game's quest screen has, in its sections, with the keys FTB Quests writes (read from its jar).
// kind: bool, tri (Default / Yes / No: left out of the file when Default), int, num, text, or a list of [value, label].
// A setting equal to its default is left out of the file, as the game does.
const QB_PROGRESSION = [['default', 'Default (the chapter\'s)'], ['linear', 'Linear'], ['flexible', 'Flexible']];
const QB_QUEST_SETTINGS = [
  ['Quest', [['disable_toast', 'Disable completion toast', 'bool', false, 'No pop-up in the corner when it is done']]],
  ['Appearance', [['shape', 'Shape', QB_SHAPES.map(x => [x, x || 'Chapter default']), ''], ['size', 'Size', 'num', 1],
    ['icon_scale', 'Icon scaling', 'num', 1], ['min_width', 'Min opened quest window width', 'int', 0],
    ['x', 'X', 'num', 0, 'Where it sits in the chapter'], ['y', 'Y', 'num', 0]]],
  ['Visibility', [['hide_details_until_startable', 'Hide details until startable', 'tri'], ['hide_lock_icon', 'Hide lock icon', 'bool', false],
    ['hide_until_deps_complete', 'Hide quest until dependencies complete', 'tri'], ['hide_until_deps_visible', 'Hide quest until dependencies visible', 'tri'],
    ['hide_text_until_complete', 'Hide text until quest is completed', 'tri'], ['invisible', 'Invisible until completed', 'bool', false],
    ['invisible_until_tasks', 'Invisible until X tasks are completed', 'int', 0, 'Only counts when Invisible is on']]],
  ['Dependencies', [['dependency_requirement', 'Dependency requirement', [['all_completed', 'All completed'], ['one_completed', 'One completed'], ['all_started', 'All started'], ['one_started', 'One started']], 'all_completed', 'The quests it needs are on the Lines tab'],
    ['hide_dependency_lines', 'Hide dependency lines', 'tri'], ['hide_dependent_lines', 'Hide dependent lines', 'bool', false],
    ['max_completable_dependents', 'Max completable dependents', 'int', 0, '0 means no limit'], ['min_required_dependencies', 'Min required dependencies', 'int', 0, '0 means all of them']]],
  ['Misc', [['disable_jei', 'Disable JEI recipe', 'tri'], ['guide_page', 'Guide page', 'text', ''], ['ignore_reward_blocking', 'Ignore reward blocking', 'bool', false],
    ['optional', 'Optional quest', 'bool', false, 'Not needed to finish the chapter'], ['progression_mode', 'Progression mode', QB_PROGRESSION, 'default'],
    ['repeat_cooldown', 'Quest repeat cooldown', 'int', 0, 'Seconds before it can be done again'], ['can_repeat', 'Repeatable quest', 'tri'],
    ['require_sequential_tasks', 'Sequential task completion', 'tri', null, 'Tasks must be done in order']]]];
// one settings form, used by the quest page (and next by chapters, the quest book and reward tables)
function qbSettingsForm(sections, obj, setFn, ro) {
  return sections.map(([title, fields]) => '<details class="qb-card qb-sett" open><summary><h4>' + esc(title) + '</h4></summary><div class="qb-sgrid">' + fields.map(([k, label, kind, def, help]) => {
    const v = obj[k], has = v !== undefined, dis = ro ? ' disabled' : '', on = 'onchange="' + setFn + '(\'' + k + '\',';
    let input;
    if (kind === 'bool') input = '<input type="checkbox"' + (v ? ' checked' : '') + dis + ' ' + on + 'this.checked,' + JSON.stringify(def).replace(/"/g, '&quot;') + ')">';
    else if (kind === 'tri') input = '<select' + dis + ' ' + on + "this.value==='d'?undefined:this.value==='y',undefined)\">" + [['d', 'Default'], ['y', 'Yes'], ['n', 'No']].map(([x, l]) =>
      '<option value="' + x + '"' + ((x === 'd' && !has) || (x === 'y' && v === true) || (x === 'n' && v === false) ? ' selected' : '') + '>' + l + '</option>').join('') + '</select>';
    else if (Array.isArray(kind)) input = '<select' + dis + ' ' + on + 'this.value,' + JSON.stringify(def).replace(/"/g, '&quot;') + ')">' + kind.map(([x, l]) =>
      '<option value="' + esc(x) + '"' + ((has ? v : def) === x ? ' selected' : '') + '>' + esc(l) + '</option>').join('') + '</select>';
    else input = '<input' + (kind === 'text' ? '' : ' type="number"' + (kind === 'int' ? ' step="1"' : ' step="any"')) + ' value="' + esc(has ? v : (def ?? '')) + '"' + dis + ' style="width:' + (kind === 'text' ? '100%' : '110px') + '" ' +
      on + (kind === 'text' ? 'this.value' : 'this.value===\'\'?undefined:+this.value') + ',' + JSON.stringify(def).replace(/"/g, '&quot;') + ')">';
    return '<label class="qb-srow' + (has ? ' set' : '') + '"><span>' + esc(label) + (help ? '<small class="q-sub">' + esc(help) + '</small>' : '') + '</span>' + input + '</label>';
  }).join('') + '</div></details>').join('');
}
function qbQuestSet(k, v, def) { qbSet(d => { if (v === undefined || v === def || (v === '' && !def)) delete d.quest[k]; else d.quest[k] = v; }); }
function qbAbout() {
  const q = qbQ(), t = QB.d.text, ro = qbRO(), icon = (q.icon && (q.icon.id || q.icon.item)) || '';
  return '<div class="qb-card"><h4>Text</h4>' +
      '<label class="qb-field"><span>Subtitle</span><input value="' + esc(t.subtitle || '') + '" ' + (ro ? 'disabled' : '') + ' style="width:100%" onchange="qbText(\'subtitle\',this.value)"></label>' +
      '<label class="qb-field"><span>Description</span><textarea class="qb-desc" ' + (ro ? 'disabled' : '') + ' onchange="qbText(\'description\',this.value?this.value.split(\'\\n\'):[])">' +
      esc((t.description || []).join('\n')) + '</textarea></label><div class="q-sub">Formatting codes like &amp;7 work in game. The title is at the top of the page.</div>' +
      '<div class="qb-row">Icon ' + (ro ? _craftImg(icon, 18) + ' ' + esc(QB.d.names[icon] || icon || 'from its first task') : qbItemField('icon', icon) +
      (icon ? ' <a class="q-sub" onclick="qbSet(d=>{delete d.quest.icon})">use its first task</a>' : ' <span class="q-sub">(from its first task)</span>')) + '</div></div>' +
    '<div class="q-sub" style="margin:4px 2px 8px">The same settings as the game\'s quest screen. A setting left at its default stays out of the file; ones you changed are marked.</div>' +
    qbSettingsForm(QB_QUEST_SETTINGS, q, 'qbQuestSet', ro);
}
function qbRelies() {
  if (QB.relies === null) {
    QB.relies = 'loading';
    api('/api/quests/quest/' + encodeURIComponent(QB.id)).then(r => { QB.relies = r; }, () => { QB.relies = { relies: null }; }).then(() => { if (QB.tab === 'relies') qbRender(); });
  }
  if (QB.relies === 'loading') return '<div class="loading">Loading…</div>';
  const r = QB.relies.relies;
  if (!r) return '<div class="qb-card q-sub">Put the quest in a chapter to see what it relies on along its lines.</div>';
  return '<div class="qb-card">' + (r.map(x => '<div class="qp-rely"><div class="qp-rely-head">' + _qpItem(x.item, x.name) + (x.age != null ? ' <span class="age-pill">' + esc(x.age_name) + '</span>' : ' <span class="qp-bad">can\'t trace</span>') + '</div>' +
    (x.stations.length ? x.stations.map(st => '<div class="qp-rely-row">Made at ' + _qpItem(st.item, st.name) + (st.others ? ' <span class="q-sub">(or ' + st.others + ' like it)</span>' : '') + ': ' + _qpShown(st.shown_by) + '</div>').join('')
      : '<div class="qp-rely-row q-sub">Needs no station: found, dropped, crafted by hand, or made a way nobody has mapped.</div>') +
    (x.gate ? '<div class="qp-rely-row">Its age opens with ' + _qpItem(x.gate.item, x.gate.name) + ': ' + _qpShown(x.gate.shown_by) + '</div>' : '') + '</div>').join('') ||
    '<div class="q-sub">It asks for no items.</div>') + '</div>';
}

/* ---------- checks: below the work ---------- */
function qbProblem(p) {
  const n = p.task ? '<b>Task ' + p.task + '</b> ' : '';
  switch (p.kind) {
    case 'no_tasks': return '<b>No tasks.</b> Add at least one thing to do, even a checkmark. Until it has one it stays a draft, and export leaves it out.';
    case 'empty_task': return n + '<b>is missing ' + esc(p.needs) + '.</b> Pick one.';
    case 'not_in_pack': return '<b>' + esc(p.item) + ' isn\'t in this pack.</b> ' + (p.reward ? 'A reward gives it.' : 'A task asks for it.') + ' Pick another item.';
    case 'unreadable_filter': return n + '<b>uses a filter Pack Forge can\'t follow yet.</b> It works in game, but the checks can\'t see which items it accepts.';
    case 'not_checked': return n + '<b>(' + esc((QB_TYPE[p.type] || [0, p.type])[1]) + ') isn\'t checked.</b> Pack Forge keeps it as it is.';
    case 'needs_itself': return '<b>It needs itself.</b> Take it out of its own Needs.';
    case 'needs_missing': return '<b>It needs a quest that isn\'t there</b> (' + esc(p.quest) + '). Take it out, or bring that quest back.';
    case 'no_chapter': return '<b>Not in a chapter yet.</b> It stays a draft, and export leaves it out, until it has one; and the line checks (taught before it\'s assigned, too early) run once it\'s in one.';
    default: return _qpProblem(p);
  }
}
function qbChecks() {
  const ps = QB.d.problems || [];
  if (QB.view === 'live') return '<div class="qb-checks qb-muted">Checks run on the draft. Switch to Draft to see them.</div>';
  return '<div id="qb-checks">' + (ps.length ? '<div class="qb-checks qb-bad"><b>⚠ ' + ps.length + ' thing' + (ps.length > 1 ? 's' : '') + ' to look at</b>' +
    ps.map(p => '<div class="qb-c">' + qbProblem(p) + '</div>').join('') + '</div>' : '<div class="qb-checks qb-good">✓ Nothing to fix: this quest reads cleanly.</div>') +
    (QB.d.repeat_ok ? '<div class="qb-checks qb-muted">Marked a repeat on purpose: the repeat check passes it over. <a class="btn-sm" onclick="qbRepeatOk(false)">Undo</a></div>' : '') + '</div>';
}
async function qbRepeatOk(on) {
  const r = await post('/api/quests/edit/' + encodeURIComponent(QB.id) + '/repeatok', {on});
  if (r.error) { alert(r.error); return; }
  await qbLoad();
}
function qbRenderChecksPending() { const el = document.getElementById('qb-checks'); if (el) el.style.opacity = '.5'; }

/* ---------- the page ---------- */
const QB_STATE = { live: ['as live', ''], changed: ['changed in draft', 'qb-draft'], new: ['draft only', 'qb-draft'], removed: ['taken out in draft', 'qb-gone'] };
function qbModes() {
  return '<div class="qb-modes">' + [['draft', 'In the tool'], ['live', 'In the game']].map(([k, l]) =>
    '<a class="' + (QB.view === k ? 'on' : '') + '" onclick="QB.view=\'' + k + '\';qbLoad()">' + l + '</a>').join('') +
    '<span class="q-sub" id="qb-saved">' + (QB.view === 'draft' ? 'Edits save to the draft as you go. Nothing is written to the pack until export.'
      : QB.view === 'live' ? 'The quest as the pack has it now. Read only.' : 'Everything the draft would change on export.') + '</span></div>';
}
// the mods a player needs installed for this quest: each task item's easiest route, and what the rest come from
function qbModsLine(m) {
  if (!m) return '';
  const pills = m.mods.map(x => '<a class="cat-pill sm" style="--c:#6aa7ff;cursor:pointer" onclick="location.hash=\'mod/' + esc(x.id) + '\'" title="Needed for: ' + esc(x.via.join(', ')) + '">' + esc(x.name) + '</a>').join('');
  return '<div class="qb-mods"><span class="q-sub" title="Every mod on the easiest way to get what it asks for, and the mods of what it gives">Mods needed:</span> ' +
    (pills || '<span class="q-sub">Minecraft only</span>') +
    (m.unreachable.length ? ' <span class="q-sub" title="' + esc(m.unreachable.join(', ')) + '">· ' + m.unreachable.length + ' item' + (m.unreachable.length > 1 ? 's' : '') + ' with no traced way to make</span>' : '') + '</div>';
}
function qbRender() {
  const d = QB.d, q = d.quest, box = document.getElementById('quest-page'), ro = qbRO();
  const icon = (q.icon && (q.icon.id || q.icon.item)) || ((q.tasks || []).find(t => t.item && t.item.id && t.item.id !== QB_FILTER) || { item: {} }).item.id;
  const st = QB_STATE[d.state] || ['', ''];
  const tabs = [['tasks', 'Asks for', (q.tasks || []).length], ['rewards', 'Gives', (q.rewards || []).length],
    ['lines', 'Lines', d.needs.length + d.opens.length], ['about', 'Settings'], ['relies', 'Relies on']];
  const pane = { tasks: qbTasks, rewards: qbRewards, lines: qbLines, about: qbAbout, relies: qbRelies }[QB.tab]();
  box.innerHTML =
    '<div class="qp-crumbs"><a onclick="goView(\'tiers\')">Ages map</a> › ' + (d.chapter ? '<a onclick="openChapterPage(\'' + esc(d.chapter) + '\')">' + esc(d.chapter_title) + '</a>' : '<i>not in a chapter</i>') +
      ' › <b>' + esc(d.text.title || 'Quest') + '</b></div>' + qbModes() +
    '<div class="qp-head"><span class="q-d-ico">' + (icon ? _craftImg(icon, 44) : '<span class="qb-noicon">?</span>') + '</span><div class="qb-grow">' +
      '<input class="qb-title" value="' + esc(d.text.title || '') + '" placeholder="Title (or it takes its first task\'s name)" ' + (ro ? 'disabled' : '') + ' onchange="qbText(\'title\',this.value)">' +
      '<input class="qb-sub-in" value="' + esc(d.text.subtitle || '') + '" placeholder="subtitle" ' + (ro ? 'disabled' : '') + ' onchange="qbText(\'subtitle\',this.value)">' +
      '<div class="q-badges">' + (st[0] ? '<span class="' + st[1] + '">' + st[0] + '</span>' : '') + '<span class="q-b-id" title="quest id">' + esc(d.id) + '</span></div>' + qbModsLine(d.mods) + '</div>' +
      '<div class="qb-side">' + (ro ? '' : '<label class="q-sub">Chapter <select onchange="const v=this.value;qbSet(d=>{d.chapter=v})"><option value="">(none yet)</option>' +
        d.chapters.map(c => '<option value="' + esc(c.id) + '"' + (c.id === d.chapter ? ' selected' : '') + '>' + esc(c.title) + '</option>').join('') + '</select></label>') +
        '<div>' + (d.state === 'live' || QB.view === 'live' ? '' : '<button class="btn-sm" onclick="qbRevert()">' + (d.state === 'new' ? 'Delete' : 'Undo changes') + '</button> ') +
        (d.state === 'removed' || d.state === 'new' || QB.view === 'live' ? '' : '<button class="btn-sm" onclick="qbRemove()">Take out</button> ') +
        '<button class="btn-sm" onclick="qbNew(QB.d.chapter)">+ New quest</button></div></div></div>' +
    '<div class="mp-tabs qp-tabs">' + tabs.map(t => '<a class="mp-tab' + (t[0] === QB.tab ? ' on' : '') + '" onclick="QB.tab=\'' + t[0] + '\';qbRender()">' + t[1] +
      (t[2] !== undefined ? ' <span class="mf-note">' + t[2] + '</span>' : '') + '</a>').join('') + '</div>' +
    pane + qbChecks();
}
async function qbRevert() {
  const isNew = QB.d.state === 'new';
  if (isNew && !confirm('Delete this quest? It only exists in the draft.')) return;
  await post('/api/quests/edit/' + encodeURIComponent(QB.id) + '/' + (isNew ? 'remove' : 'revert'), {});
  if (isNew) { goView('qlist'); return; }
  await qbLoad();
}
// Take out (PF-85): shows what needs this quest, and what they will need instead, so nothing is left needing a quest that is gone.
const _qr = { keep: '', q: '' };
function qbRemove() {
  const d = QB.d, title = (d.text && d.text.title) || 'this quest';
  _qr.keep = ''; _qr.q = '';
  document.getElementById('qr-pop')?.remove();
  const el = document.createElement('div'); el.id = 'qr-pop';
  el.innerHTML = '<div class="qb-modal" onclick="if(event.target===this)this.parentElement.remove()"><div class="qb-dlg qr-dlg">' +
    '<h3>Take out ' + esc(title) + '?</h3><div class="qb-dlg-body">' +
    '<p class="q-sub" style="margin:0">It stays in the game until export, and Undo changes brings it back.</p>' +
    (d.opens.length ? '<h4>' + d.opens.length + (d.opens.length === 1 ? ' quest needs' : ' quests need') + ' it</h4><div class="qb-rows qr-list">' +
      d.opens.map(n => '<div class="qb-row"><span class="qb-grow">' + esc(n.title) + '</span><span class="q-sub">' + esc(n.chapter) + '</span></div>').join('') + '</div>' +
      '<h4>Replace it with <span class="q-sub">(optional: the quest that does the same job, such as the copy you keep)</span></h4>' +
      '<input id="qr-q" class="qb-wide" placeholder="Search quests by name" oninput="_qr.q=this.value;qrDraw()"><div id="qr-hits" class="qb-rows qr-list"></div>' +
      '<div id="qr-then" class="qr-then"></div>'
      : '<p style="margin:0">Nothing needs it, so taking it out leaves no quest waiting.</p>') +
    '</div><div class="qb-dlg-foot"><span class="q-sp"></span><button class="btn-sm" onclick="document.getElementById(\'qr-pop\').remove()">Cancel</button> ' +
    '<button class="btn-sm qb-pri" onclick="qrGo()">Take out</button></div></div></div>';
  document.body.appendChild(el);
  if (d.opens.length) { qrDraw(); document.getElementById('qr-q').focus(); }
}
function qrDraw() {
  const d = QB.d, words = _qr.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const hits = words.length ? d.quests.filter(q => q.id !== QB.id && words.every(w => (q.title + ' ' + q.chapter).toLowerCase().includes(w))).slice(0, 8) : [];
  document.getElementById('qr-hits').innerHTML = hits.map(q => '<div class="qb-row qb-click' + (q.id === _qr.keep ? ' on' : '') + '" onclick="_qr.keep=\'' + esc(q.id) + '\';qrDraw()">' +
    '<span class="qb-grow">' + esc(q.title) + '</span><span class="q-sub">' + esc(q.chapter) + '</span></div>').join('') ||
    (words.length ? '<div class="q-sub">No quest matches.</div>' : '');
  const keep = d.quests.find(q => q.id === _qr.keep);
  const then = (keep ? [keep.title + ' (' + keep.chapter + ')'] : []).concat(d.needs.map(n => n.title + (n.chapter ? ' (' + n.chapter + ')' : '')));
  document.getElementById('qr-then').innerHTML = '<b>They will need instead:</b> ' + (then.length ? then.map(esc).join(', ') :
    'nothing: this quest needed nothing, so they can start sooner') +
    (keep ? ' <a class="btn-sm" onclick="_qr.keep=\'\';qrDraw()">clear</a>' : '');
}
async function qrGo() {
  const r = await post('/api/quests/edit/' + encodeURIComponent(QB.id) + '/remove', {keep: _qr.keep});
  if (r.error) { alert(r.error); return; }
  document.getElementById('qr-pop')?.remove();
  await qbLoad();
}
