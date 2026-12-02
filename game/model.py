"""Game simulation. No pygame here, so it can be tested without a window.

Every player shoots at the same pool of moving targets; whoever hits a target
scores it, and the most targets when the timer ends wins. Lasers pass through
other players' blasters.

Coordinates are arena-local: (0, 0) is the arena's top-left, y grows downward.
Angles are in degrees; positive is clockwise on screen.
"""

import math
import random
from dataclasses import dataclass

from input.controller import ControllerState

from . import config as C

# Direction each edge's blaster faces when aim == 0 (straight into the arena).
INWARD = {"top": 90.0, "right": 180.0, "bottom": -90.0, "left": 0.0}


def edge_position(edge, slide):
    s = C.EDGE_MARGIN + slide * (C.ARENA - 2 * C.EDGE_MARGIN)
    if edge == "top":
        return (s, 0.0)
    if edge == "right":
        return (float(C.ARENA), s)
    if edge == "bottom":
        return (s, float(C.ARENA))
    return (0.0, s)


@dataclass
class Player:
    idx: int
    name: str
    color: tuple
    shape: str
    edge: str
    slide: float = 0.5
    aim: float = 0.0
    cooldown: float = 0.0
    score: int = 0     # targets hit
    shots: int = 0
    laser_width: float = 6.0   # px; this player's own beam width and hitbox (see Game.set_laser_width)
    pierce: bool = True        # piercing laser: goes to the wall and pops every target it touches
    laser_color: tuple | None = None   # (R, G, B) for the beam, or None for the player's own color
    hit_shots: int = 0         # shots that touched at least one target

    @property
    def pos(self):
        return edge_position(self.edge, self.slide)

    @property
    def heading(self):
        return INWARD[self.edge] + self.aim

    @property
    def direction(self):
        h = math.radians(self.heading)
        return (math.cos(h), math.sin(h))

    @property
    def beam_color(self):
        """The color this player's laser is drawn in."""
        return self.laser_color if self.laser_color is not None else self.color

    @property
    def accuracy(self):
        """Percent of shots that touched at least one target (0 if nothing fired yet).
        A piercing shot that pops several targets still counts as one hit shot."""
        return round(100 * self.hit_shots / self.shots) if self.shots else 0


@dataclass
class Beam:
    shooter: int
    color: tuple
    x0: float
    y0: float
    x1: float
    y1: float
    hit: bool
    width: float = 6.0      # the shooter's laser width when it fired
    pierce: bool = False    # whether it went through targets to the wall
    age: float = 0.0


@dataclass
class Target:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    age: float = 0.0
    radius: float = C.TARGET_RADIUS


@dataclass
class Pop:
    """Short burst effect left behind when a target is hit."""
    x: float
    y: float
    age: float = 0.0


def _ray_exit_t(ox, oy, dx, dy):
    ts = []
    if dx > 1e-9:
        ts.append((C.ARENA - ox) / dx)
    elif dx < -1e-9:
        ts.append(-ox / dx)
    if dy > 1e-9:
        ts.append((C.ARENA - oy) / dy)
    elif dy < -1e-9:
        ts.append(-oy / dy)
    return min(ts)


def _ray_circle_t(ox, oy, dx, dy, cx, cy, r):
    fx, fy = cx - ox, cy - oy
    t = fx * dx + fy * dy
    if t < 0:
        return None
    d2 = fx * fx + fy * fy - t * t
    if d2 > r * r:
        return None
    return max(0.0, t - math.sqrt(r * r - d2))


class Game:
    def __init__(self, n_players=1, round_seconds=C.ROUND_SECONDS, seed=None):
        if not 1 <= n_players <= len(C.PLAYERS):
            raise ValueError(f"n_players must be between 1 and {len(C.PLAYERS)}, got {n_players}")
        self.round_seconds = round_seconds
        self.rng = random.Random(seed)
        self.players = [Player(i, *C.PLAYERS[i][:3], C.PLAYERS[i][3]) for i in range(n_players)]
        if n_players == 1:
            self.players[0].edge = C.SOLO_EDGE
        for p in self.players:
            self.set_laser_width(p.idx, C.LASER_WIDTHS[min(p.idx, len(C.LASER_WIDTHS) - 1)])
            self.set_pierce(p.idx, C.LASER_PIERCE[min(p.idx, len(C.LASER_PIERCE) - 1)])
            self.set_laser_color(p.idx, C.LASER_COLORS[min(p.idx, len(C.LASER_COLORS) - 1)])
        self.targets: list[Target] = []
        self.pops: list[Pop] = []
        self.spawn_timer = 0.0
        self.beams: list[Beam] = []
        self.events: list[tuple] = []   # ("shot", idx) / ("target", idx, x, y) / ..., drained by the caller
        self.phase = "ready"            # ready -> playing -> over
        self.time_left = float(round_seconds)

    @property
    def target_count(self):
        """How many targets are on screen at once: more players, more targets."""
        return C.TARGET_COUNT + (len(self.players) - 1) * C.TARGET_COUNT_PER_EXTRA_PLAYER

    def start(self):
        for p in self.players:
            p.score = p.shots = p.hit_shots = 0
            p.cooldown = 0.0
        self.beams.clear()
        self.targets.clear()
        self.pops.clear()
        self.spawn_timer = 0.0
        self.time_left = float(self.round_seconds)
        self.phase = "playing"
        self.events.append(("round_start",))

    def ranking(self):
        """Best first; ties go to the player who needed fewer shots."""
        return sorted(self.players, key=lambda p: (-p.score, p.shots, p.idx))

    def winners(self):
        top = max(p.score for p in self.players)
        return [p for p in self.players if p.score == top]

    def set_laser_width(self, idx, width):
        """Set ONE player's laser width (clamped to the configured range). Other players
        keep their own. Returns the width actually set."""
        width = min(C.LASER_WIDTH_MAX, max(C.LASER_WIDTH_MIN, float(width)))
        self.players[idx].laser_width = width
        return width

    def change_laser_width(self, idx, steps):
        """Grow (steps > 0) or shrink (steps < 0) one player's laser by LASER_WIDTH_STEP per step."""
        return self.set_laser_width(idx, self.players[idx].laser_width + steps * C.LASER_WIDTH_STEP)

    def set_laser_color(self, idx, color):
        """Set ONE player's laser color: an (R, G, B) tuple with values 0-255, or None for
        the player's own color. Other players keep their own. Returns the color set."""
        if color is not None:
            if len(color) != 3 or not all(isinstance(c, int) and 0 <= c <= 255 for c in color):
                raise ValueError(f"laser color must be (R, G, B) with whole numbers 0-255, got {color!r}")
            color = tuple(color)
        self.players[idx].laser_color = color
        return color

    def set_pierce(self, idx, on):
        """Turn piercing on or off for ONE player's laser; other players keep their own."""
        self.players[idx].pierce = bool(on)

    def _trace(self, p):
        """Work out which targets p's laser would hit and where the beam ends.

        Used for real shots and for the aim guide, so the preview always matches
        what a shot would do. Returns (hits, (x0, y0, x1, y1)): `hits` lists the
        targets popped, nearest first. Other players' blasters never block it.

        The beam has p's width: it touches a target when the target's center is
        within (target radius + half the beam width) of the beam's center line.
        A piercing beam runs to the wall and hits EVERY target it touches; a
        normal beam stops at the first one.
        """
        ox, oy = p.pos
        dx, dy = p.direction
        reach = p.laser_width / 2
        t_wall = _ray_exit_t(ox, oy, dx, dy)
        touched = []
        for tg in self.targets:
            t = _ray_circle_t(ox, oy, dx, dy, tg.x, tg.y, tg.radius + reach)
            if t is not None and t < t_wall:
                touched.append((t, tg))
        touched.sort(key=lambda pair: pair[0])
        if p.pierce or not touched:
            hits, t_end = [tg for _, tg in touched], t_wall
        else:
            hits, t_end = [touched[0][1]], touched[0][0]
        return hits, (ox, oy, ox + dx * t_end, oy + dy * t_end)

    def aim_line(self, p):
        """Where p's laser would end if it fired right now: (x0, y0, x1, y1, will_hit)."""
        hits, line = self._trace(p)
        return (*line, bool(hits))

    def aim_hits(self, p):
        """The targets p's laser would pop if it fired right now."""
        return self._trace(p)[0]

    def _spawn_target(self):
        lo, hi = C.TARGET_MARGIN, C.ARENA - C.TARGET_MARGIN
        for _ in range(30):  # keep new targets from overlapping existing ones
            x, y = self.rng.uniform(lo, hi), self.rng.uniform(lo, hi)
            if all(math.hypot(x - t.x, y - t.y) > 3 * C.TARGET_RADIUS for t in self.targets):
                break
        speed = self.rng.uniform(*C.TARGET_SPEED)
        angle = self.rng.uniform(0, 2 * math.pi)
        self.targets.append(Target(x, y, speed * math.cos(angle), speed * math.sin(angle),
                                   self.rng.uniform(*C.TARGET_LIFE)))

    def _update_targets(self, dt):
        lo, hi = C.TARGET_MARGIN, C.ARENA - C.TARGET_MARGIN
        for t in self.targets:
            t.age += dt
            t.x += t.vx * dt
            t.y += t.vy * dt
            if not lo <= t.x <= hi:
                t.x = min(hi, max(lo, t.x))
                t.vx = -t.vx
            if not lo <= t.y <= hi:
                t.y = min(hi, max(lo, t.y))
                t.vy = -t.vy
        self.targets = [t for t in self.targets if t.age < t.life]
        if len(self.targets) < self.target_count:
            self.spawn_timer -= dt
            if self.spawn_timer <= 0:
                self._spawn_target()
                self.spawn_timer = C.TARGET_SPAWN_DELAY

    def update(self, dt, states: list[ControllerState]):
        for p, s in zip(self.players, states):
            p.slide = min(1.0, max(0.0, s.slide))
            p.aim = min(C.AIM_LIMIT, max(-C.AIM_LIMIT, s.aim))

        playing = self.phase == "playing"
        if playing:
            self.time_left -= dt
            if self.time_left <= 0:
                self.time_left = 0.0
                self.phase = "over"
                self.events.append(("round_end",))
                playing = False

        for b in self.beams:
            b.age += dt
        self.beams = [b for b in self.beams if b.age < C.BEAM_SECONDS]
        for pop in self.pops:
            pop.age += dt
        self.pops = [pop for pop in self.pops if pop.age < C.POP_SECONDS]
        for p in self.players:
            p.cooldown = max(0.0, p.cooldown - dt)

        if not playing:
            return
        self._update_targets(dt)

        # All shots this frame are traced against the same targets, then resolved
        # together. If several players hit the same target in one frame, one of
        # them is picked at random so no player number has priority.
        claims = {}   # id(target) -> (target, [players who hit it])
        for p, s in zip(self.players, states):
            if not (s.fire and p.cooldown <= 0):
                continue
            p.cooldown = C.FIRE_COOLDOWN
            p.shots += 1
            hits, (x0, y0, x1, y1) = self._trace(p)
            self.beams.append(Beam(p.idx, p.beam_color, x0, y0, x1, y1, bool(hits), p.laser_width, p.pierce))
            self.events.append(("shot", p.idx))
            if hits:
                p.hit_shots += 1
            for target in hits:
                claims.setdefault(id(target), (target, []))[1].append(p)

        for target, shooters in claims.values():
            winner = self.rng.choice(shooters)
            self.targets.remove(target)
            self.pops.append(Pop(target.x, target.y))
            winner.score += 1
            self.events.append(("target", winner.idx, target.x, target.y))
