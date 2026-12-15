"""Curved dependency lines: a quest's ``dep_control_pts`` bend the line from each of its dependencies.

FTB Quests stores two control points per dependency on the dependent quest, ``[x1, y1, x2, y2]`` in grid units,
and draws a cubic Bézier from the dependency's centre to the quest's centre: the first point pulls near the
dependency's end, the second near this quest's end.

The game does not draw the curve through the stored points. QuestButton.positionControlPoints (FTB Quests
2101.1.41) places a control point with the quest-button formula, which takes the point as the top-left of a quest
the size of the quest that owns the line and leaves out the half-size centring. So each drawn point sits
``CONTROL_OFFSET * size`` grid units up and left of the stored one, ``size`` being the owning (dependent) quest's.
"""

from __future__ import annotations

from .geometry import bezier

# The theme's quest_spacing: the game's gap between quest buttons is zoom * quest_spacing / 4 pixels.
QUEST_SPACING = 1.0
# Grid units per unit of the owning quest's size: button side bs = 1.5 * zoom, gap bp = zoom * QUEST_SPACING / 4,
# offset bs / 2 / (bs + bp). About 0.43 with the default theme, which matches the in-game ring test.
CONTROL_OFFSET = 0.75 / (1.5 + QUEST_SPACING / 4)
# Straight pieces a curve is cut into for the lint.
CURVE_SEGMENTS = 24


def drawn_points(stored, size):
    """((x1, y1), (x2, y2)): where the game draws the control points stored as ``stored`` on a quest of ``size``."""
    k = CONTROL_OFFSET * size
    x1, y1, x2, y2 = stored
    return (x1 - k, y1 - k), (x2 - k, y2 - k)


def curve_points(desired, size):
    """The ``[x1, y1, x2, y2]`` to store in ``dep_control_pts`` so the game draws the control points at ``desired``
    (the same four numbers) on a quest of ``size``. The inverse of drawn_points."""
    k = CONTROL_OFFSET * size
    x1, y1, x2, y2 = desired
    return [x1 + k, y1 + k, x2 + k, y2 + k]


def graph_curves(graph):
    """{(dependency id, dependent id): drawn control points} for every same-chapter line the file bends."""
    out = {}
    for d, q in graph.edges():
        quest = graph.by_id[q]
        stored = quest.control_pts.get(d)
        if stored is not None:
            out[(d, q)] = drawn_points(stored, quest.size)
    return out


def edge_path(pos, edge, curves=None):
    """The line of ``edge`` as a polyline: its two ends, or the curve cut into CURVE_SEGMENTS pieces."""
    a, b = pos[edge[0]], pos[edge[1]]
    c = (curves or {}).get(edge)
    if c is None:
        return [a, b]
    return bezier(a, c[0], c[1], b, CURVE_SEGMENTS)
