"""Game simulation. No pygame here, so it can be tested without a window.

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
    alive: bool = True
    respawn_left: float = 0.0
    protect_left: float = 0.0
    cooldown: float = 0.0
    kills: int = 0     # players eliminated, or targets hit in single-player
    deaths: int = 0
    shots: int = 0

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
    def vulnerable(self):
        return self.alive and self.protect_left <= 0


@dataclass
class Beam:
    shooter: int
    color: tuple
    x0: float
    y0: float
    x1: float
    y1: float
    hit: bool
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
        self.round_seconds = round_seconds
        self.rng = random.Random(seed)
        self.players = [Player(i, *C.PLAYERS[i][:3], C.PLAYERS[i][3]) for i in range(n_players)]
        # With a single shooter there is nobody to hit, so targets appear instead.
        self.target_mode = n_players == 1
        if self.target_mode:
            self.players[0].edge = C.SOLO_EDGE
        self.targets: list[Target] = []
        self.pops: list[Pop] = []
        self.spawn_timer = 0.0
        self.beams: list[Beam] = []
        self.events: list[tuple] = []   # ("shot", idx) / ("kill", shooter, victim), drained by the caller
        self.phase = "ready"            # ready -> playing -> over
        self.time_left = float(round_seconds)

    def start(self):
        for p in self.players:
            p.kills = p.deaths = p.shots = 0
            p.alive = True
            p.respawn_left = p.protect_left = p.cooldown = 0.0
        self.beams.clear()
        self.targets.clear()
        self.pops.clear()
        self.spawn_timer = 0.0
        self.time_left = float(self.round_seconds)
        self.phase = "playing"
        self.events.append(("round_start",))

    def ranking(self):
        return sorted(self.players, key=lambda p: (-p.kills, p.deaths, p.idx))

    def winners(self):
        top = max(p.kills for p in self.players)
        return [p for p in self.players if p.kills == top]

    def _trace(self, p, hittable_players):
        """Follow p's laser from its blaster to the first thing it hits (or the arena wall).

        Used for real shots and for the aim guide, so the preview always matches
        what a shot would do. Returns (victim, (x0, y0, x1, y1)); victim is a
        Player, a Target, or None if the beam only reaches the wall.
        """
        ox, oy = p.pos
        dx, dy = p.direction
        victim, t_hit = None, _ray_exit_t(ox, oy, dx, dy)
        for q in hittable_players:
            if q is p:
                continue
            cx, cy = q.pos
            t = _ray_circle_t(ox, oy, dx, dy, cx, cy, C.HIT_RADIUS)
            if t is not None and t < t_hit:
                victim, t_hit = q, t
        for tg in self.targets:
            t = _ray_circle_t(ox, oy, dx, dy, tg.x, tg.y, tg.radius)
            if t is not None and t < t_hit:
                victim, t_hit = tg, t
        return victim, (ox, oy, ox + dx * t_hit, oy + dy * t_hit)

    def aim_line(self, p):
        """Where p's laser would end if it fired right now: (x0, y0, x1, y1, will_hit)."""
        victim, line = self._trace(p, [q for q in self.players if q.vulnerable])
        return (*line, victim is not None)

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
        if len(self.targets) < C.TARGET_COUNT:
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
        if playing and self.target_mode:
            self._update_targets(dt)

        for p in self.players:
            p.cooldown = max(0.0, p.cooldown - dt)
            p.protect_left = max(0.0, p.protect_left - dt)
            if not p.alive:
                p.respawn_left -= dt
                if p.respawn_left <= 0:
                    p.alive = True
                    p.respawn_left = 0.0
                    p.protect_left = C.SPAWN_PROTECT
                    self.events.append(("respawn", p.idx))

        if not playing:
            return

        # Resolve all shots against the same snapshot so simultaneous shots
        # are fair (a mutual kill is possible, lower player number doesn't win ties).
        targets = [p for p in self.players if p.vulnerable]
        hits = []
        for p, s in zip(self.players, states):
            if not (s.fire and p.alive and p.cooldown <= 0):
                continue
            p.cooldown = C.FIRE_COOLDOWN
            p.shots += 1
            victim, (x0, y0, x1, y1) = self._trace(p, targets)   # victim is a Player, a Target or None
            self.beams.append(Beam(p.idx, p.color, x0, y0, x1, y1, victim is not None))
            self.events.append(("shot", p.idx))
            if victim:
                hits.append((p, victim))

        for shooter, victim in hits:
            if isinstance(victim, Target):
                if victim in self.targets:
                    self.targets.remove(victim)
                    self.pops.append(Pop(victim.x, victim.y))
                    shooter.kills += 1
                    self.events.append(("target", shooter.idx, victim.x, victim.y))
            elif victim.alive:
                victim.alive = False
                victim.respawn_left = C.RESPAWN_SECONDS
                victim.deaths += 1
                shooter.kills += 1
                self.events.append(("kill", shooter.idx, victim.idx))
