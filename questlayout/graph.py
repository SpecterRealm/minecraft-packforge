"""Dependency graph of one chapter. Format independent."""

from __future__ import annotations


class Graph:
    """Edges run dependency -> dependent. Dependencies on quests outside the
    chapter are kept in ``external`` (FTB Quests draws no line for them)."""

    def __init__(self, quests, autofocus=None):
        self.quests = list(quests)
        self.by_id = {q.id: q for q in self.quests}
        self.autofocus = autofocus
        self.preds = {q.id: [] for q in self.quests}
        self.succs = {q.id: [] for q in self.quests}
        self.external = []  # (quest id, missing dependency id)
        for q in self.quests:
            seen = set()
            for d in q.deps:
                if d in seen:
                    continue
                seen.add(d)
                if d == q.id:
                    self.external.append((q.id, d))
                elif d in self.by_id:
                    self.preds[q.id].append(d)
                    self.succs[d].append(q.id)
                else:
                    self.external.append((q.id, d))
        self.back_edges = self._find_back_edges()

    def edges(self):
        """(dependency id, dependent id) in file order."""
        return [(d, q.id) for q in self.quests for d in self.preds[q.id]]

    def _find_back_edges(self):
        """Edges that close a cycle, found by an iterative DFS in file order."""
        state, back = {}, set()
        for root in self.quests:
            if root.id in state:
                continue
            stack = [(root.id, iter(self.succs[root.id]))]
            state[root.id] = 1
            while stack:
                node, it = stack[-1]
                for nxt in it:
                    if state.get(nxt) == 1:
                        back.add((node, nxt))
                    elif nxt not in state:
                        state[nxt] = 1
                        stack.append((nxt, iter(self.succs[nxt])))
                        break
                else:
                    state[node] = 2
                    stack.pop()
        return back

    def dag_preds(self, qid):
        return [d for d in self.preds[qid] if (d, qid) not in self.back_edges]

    def dag_succs(self, qid):
        return [s for s in self.succs[qid] if (qid, s) not in self.back_edges]

    def topo_order(self):
        indeg = {q.id: len(self.dag_preds(q.id)) for q in self.quests}
        ready = [q.id for q in self.quests if indeg[q.id] == 0]
        order = []
        while ready:
            n = ready.pop(0)
            order.append(n)
            for s in self.dag_succs(n):
                indeg[s] -= 1
                if indeg[s] == 0:
                    ready.append(s)
        return order

    def layers(self):
        """Longest-path layer: sources are 0, a quest is one past its deepest dependency."""
        layer = {}
        for n in self.topo_order():
            layer[n] = max((layer[d] + 1 for d in self.dag_preds(n)), default=0)
        return layer

    def descendants(self, qid):
        seen, stack = set(), [qid]
        while stack:
            for s in self.dag_succs(stack.pop()):
                if s not in seen:
                    seen.add(s)
                    stack.append(s)
        return seen

    def ancestors(self, qid):
        seen, stack = set(), [qid]
        while stack:
            for d in self.dag_preds(stack.pop()):
                if d not in seen:
                    seen.add(d)
                    stack.append(d)
        return seen

    def hub(self):
        """The quest with the most dependents in the chapter; on a tie, the one earliest in dependency order
        (so a start quest that fans out as wide as any other quest stays the hub)."""
        if not self.quests:
            return None
        order = {n: i for i, n in enumerate(self.topo_order())}
        return max(self.quests, key=lambda q: (len(self.dag_succs(q.id)), -order[q.id], -q.index)).id

    def root(self):
        """The start quest: the autofocus quest if nothing in the chapter precedes it,
        else the source with the most descendants (file order breaks ties)."""
        if self.autofocus in self.by_id and not self.dag_preds(self.autofocus):
            return self.autofocus
        sources = [q.id for q in self.quests if not self.dag_preds(q.id)]
        if not sources:
            return self.quests[0].id if self.quests else None
        return max(sources, key=lambda s: (len(self.descendants(s)), -self.by_id[s].index))


MISSING = "(missing quest)"  # chapter name for a dependency found in no chapter


def chapter_links(chapters):
    """Where each chapter is entered from and left to, across every chapter given.

    ``chapters``: objects with ``name`` and ``quests`` (each quest with ``id`` and ``deps``).
    Returns {chapter name: {"entry": {quest id: [names]}, "exit": {quest id: [names]}}}:
    an entry quest depends on a quest in another chapter (the names are those chapters); an
    exit quest is one a quest in another chapter depends on (the names are the dependents'
    chapters). A dependency on a quest that is in none of the chapters still makes an entry,
    named ``MISSING``. A chapter with no entry quest gets its autofocus quest as entry, with
    no names, because that is where the game opens it.
    """
    home = {}
    for ch in chapters:
        for q in ch.quests:
            home.setdefault(q.id, ch.name)
    links = {ch.name: {"entry": {}, "exit": {}} for ch in chapters}
    for ch in chapters:
        for q in ch.quests:
            for d in q.deps:
                other = home.get(d, MISSING)
                if other == ch.name:
                    continue
                _add(links[ch.name]["entry"], q.id, other)
                if other != MISSING:
                    _add(links[other]["exit"], d, ch.name)
    for ch in chapters:
        af = getattr(ch, "autofocus", None)
        if not links[ch.name]["entry"] and af in {q.id for q in ch.quests}:
            links[ch.name]["entry"][af] = []
    return links


def _add(table, qid, name):
    names = table.setdefault(qid, [])
    if name not in names:
        names.append(name)
