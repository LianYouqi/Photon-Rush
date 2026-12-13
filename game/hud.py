"""Where each player's in-arena HUD goes (their big score, streak and callouts), in arena
coordinates. Shared by render.py (draws the score) and effects.py (places the callouts) so
they always line up. No pygame here.

Everything sits in a column above the player's own blaster, where they are already looking
while they aim, instead of in the score strip under the arena.
"""

from . import config as C

MARGIN = 140   # keeps a column this far from the arena's sides, so wide text never runs off


def column_x(p):
    """The x of player p's HUD column: straight above their blaster."""
    return min(C.ARENA_W - MARGIN, max(MARGIN, p.pos[0]))


def score_spot(p):
    """Centre of player p's big score."""
    return column_x(p), C.ARENA_H * C.HUD_SCORE_Y


def callout_spot(p, row=0):
    """Centre of a callout under player p's score: row 0 for streaks, 1 for milestones."""
    return column_x(p), C.ARENA_H * (C.HUD_CALLOUT_Y + row * C.HUD_CALLOUT_GAP)
