// Quest helpers shared by the quest builder (questbuilder.js) and the chapter page: links to a quest, an item,
// who shows a station first, and a whole-pack check (tierboard/agemap.py, per quest) in words.
'use strict';

function _qpRef(r) {
  return '<a class="qp-ref" onclick="openQuestPage(\'' + esc(r.id) + '\')">' + esc(r.title) + '</a>' +
    (r.same ? '' : ' <span class="q-sub">in <a onclick="openChapterPage(\'' + esc(r.chapter) + '\')">' + esc(r.chapter_title) + '</a></span>');
}
function _qpItem(id, name) {
  return '<a class="qp-item" onclick="goItem(\'' + esc(id) + '\')">' + _craftImg(id, 18) + esc(name) + '</a>';
}
function _qpShown(by) {
  if (!by) return '<span class="qp-bad">not shown before this quest</span>';
  if (by.self) return '<span class="qp-ok">shown by this quest</span>';
  return '<span class="qp-ok">shown by</span> ' + _qpRef(by);
}

function _qpProblem(p) {
  if (p.kind === 'untaught') return '<b>Assigned before it is taught.</b> ' + _qpItem(p.item, p.item_name) + ' is made at a ' +
    _qpItem(p.needs, p.needs_name) + (p.others ? ' (or ' + p.others + ' like it)' : '') + ', and no quest before this one shows one. Put a quest that does on its line, or move this quest after one.';
  if (p.kind === 'early') return '<b>Asked for too early.</b> ' + _qpItem(p.item, p.item_name) + ' needs ' + _qpItem(p.needs, p.needs_name) +
    ', which no quest before this one shows.' + (p.teachers && p.teachers.length ? ' Taught in ' + p.teachers.map(t => '<a onclick="openChapterPage(\'' + esc(t.id) + '\')">' + esc(t.title) + '</a>').join(', ') + ': link this quest off it.' : ' No chapter teaches it.');
  if (p.kind === 'repeat') return '<b>A repeat.</b> <a onclick="openQuestPage(\'' + esc(p.quest) + '\')">' + esc(p.quest_title) + '</a> in ' +
    esc(p.chapter_title) + ' asks for exactly the same items, in the same counts. Keep one, or ' +
    '<a class="btn-sm" onclick="qbRepeatOk(true)" title="Kept in the draft only: the repeat check passes it over">mark it a repeat on purpose</a>';
  if (p.kind === 'untraced') return '<b>Can\'t trace how to make</b> ' + _qpItem(p.item, p.item_name) + ': no recipe Pack Forge can follow in the capture. Check it, or say how on the <a onclick="location.hash=\'map\'">Mapping</a> page.';
  return esc(p.kind);
}

function amColorFor(pid) { return (typeof AM_COL !== 'undefined' && AM_COL[pid]) || '#8a93aa'; }
