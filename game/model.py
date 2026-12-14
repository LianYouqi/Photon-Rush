"""Game simulation. No pygame here, so it can be tested without a window.

Every player shoots at the same pool of moving targets; whoever hits a target
scores its points, and the most points when the timer ends wins. Lasers pass
through other players' blasters.

Targets come in types (config.TARGET_TYPES: size, speed, lifetime, points, color,
and how often each appears). The game keeps its own copy of the types, so they can
be changed while it runs (set_target_type, load_target_types, set_ramp). Changes
apply to targets that appear afterwards; targets already on screen keep theirs.

Coordinates are arena-local: (0, 0) is the arena's top-left, y grows downward.
Angles are in degrees; positive is clockwise on screen.
"""

import math
import random
from dataclasses import dataclass, field

from input.controller import ControllerState

from . import config as C

# Direction each edge's blaster faces when aim == 0 (straight into the arena).
INWARD = {"top": 90.0, "right": 180.0, "bottom": -90.0, "left": 0.0}


def edge_length(edge):
    """How long an arena edge is: top and bottom run the arena's width, left and right its height."""
    return C.ARENA_W if edge in ("top", "bottom") else C.ARENA_H


def edge_position(edge, slide):
    s = C.EDGE_MARGIN + slide * (edge_length(edge) - 2 * C.EDGE_MARGIN)
    if edge == "top":
        return (s, 0.0)
    if edge == "right":
        return (float(C.ARENA_W), s)
    if edge == "bottom":
        return (s, float(C.ARENA_H))
    return (0.0, s)


@dataclass
class Player:
    idx: int
    name: str
    color: tuple
    shape: str
    edge: str
    slide: float = 0.5
    station: float = 0.5       # where the blaster stays when config.SLIDE is off (a slide value)
    aim: float = 0.0
    cooldown: float = 0.0
    score: int = 0     # points: each target is worth its type's points
    targets: int = 0   # targets hit
    shots: int = 0
    laser_width: float = 6.0   # px; this player's own beam width and hitbox (see Game.set_laser_width)
    bounces: int = 0           # wall bounces on every shot (see Game.set_bounces); ricochet adds more
    pierce: bool = True        # piercing laser: goes to the wall and pops every target it touches
    laser_color: tuple | None = None   # (R, G, B) for the beam, or None for the player's own color
    hit_shots: int = 0         # shots that touched at least one target
    streak: int = 0            # shots in a row that hit something; a miss resets it
    best_streak: int = 0       # longest streak this round
    abilities: dict = field(default_factory=dict)   # active abilities: name -> seconds left

    def has(self, ability):
        return self.abilities.get(ability, 0) > 0

    @property
    def total_bounces(self):
        """Wall bounces a shot gets: the player's own bounces, plus RICOCHET_BOUNCES while
        "ricochet" is active."""
        return self.bounces + (max(0, int(C.RICOCHET_BOUNCES)) if self.has("ricochet") else 0)

    @property
    def beam_width(self):
        """The width the laser actually fires at: laser_width, plus the "grow" bonus while active."""
        bonus = C.GROW_WIDTH_BONUS if self.has("grow") else 0
        return min(C.LASER_WIDTH_MAX, self.laser_width + bonus)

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

    @property
    def multiplier(self):
        """What each target hit is worth right now: x1, then +1 every STREAK_STEP hits in a row."""
        if not C.STREAK:
            return 1
        return min(C.STREAK_MAX, 1 + self.streak // C.STREAK_STEP)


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
    path: tuple = ()        # every corner from muzzle to end ((x0, y0) ... (x1, y1)); more than two
                            # points when the shot ricocheted. Empty = a straight line x0,y0 -> x1,y1.
    shot: int = 0           # which of the shooter's shots this was (the renderer shades each one)


@dataclass
class Target:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    radius: float
    points: int = 1
    color: tuple = (235, 64, 52)
    kind: str = "standard"      # its name in the game's target types
    age: float = 0.0
    # Ability targets only (see config.ABILITY_TYPES); a normal target has ability None.
    ability: str | None = None
    duration: float = 0.0       # how long the ability lasts for whoever hits it
    glitch_every: tuple = (0.0, 0.0)
    glitch_distance: float = 0.0
    glitch_timer: float = 0.0   # seconds until the next teleport
    ghost: tuple | None = None  # (x, y) it last teleported from, for drawing
    ghost_age: float = 0.0


@dataclass
class Pop:
    """A hit target being zapped out of existence (drawn for POP_SECONDS). The target itself is
    already gone from the game, so it can't be hit again while this plays."""
    x: float
    y: float
    radius: float = 24.0
    color: tuple = (235, 64, 52)
    age: float = 0.0
    ability: str | None = None   # a power-up's ability, so its zap shows the power-up's look


# ---- checking target settings ---------------------------------------------
# Every way of changing target types goes through check_target_type, so a typo in
# config.py or a bad value set at runtime gives a clear message instead of a crash later.

TARGET_FIELDS = ("weight", "radius", "speed", "life", "points", "color")


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_color(color, what="color"):
    """(R, G, B) with whole numbers 0-255 -> the same as a tuple. Raises ValueError otherwise."""
    if (not isinstance(color, (tuple, list)) or len(color) != 3
            or not all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255 for c in color)):
        raise ValueError(f"{what} must be (R, G, B) with whole numbers 0-255, got {color!r}")
    return tuple(color)


def _check_range(value, what, positive):
    if (not isinstance(value, (tuple, list)) or len(value) != 2
            or not all(_is_number(v) for v in value)):
        raise ValueError(f"{what} must be (min, max), got {value!r}")
    lo, hi = value
    if lo > hi or lo < 0 or (positive and lo == 0):
        need = "above 0" if positive else "0 or more"
        raise ValueError(f"{what} must be (min, max) with min <= max and both {need}, got {value!r}")
    return (float(lo), float(hi))


def check_target_type(name, props):
    """Check one target type's settings. Returns a clean copy; raises ValueError
    naming the type and the setting that is wrong."""
    if not isinstance(name, str) or not name:
        raise ValueError(f"a target type's name must be text, got {name!r}")
    if not isinstance(props, dict):
        raise ValueError(f"target type '{name}' must be a dict of settings, got {props!r}")
    unknown = sorted(set(props) - set(TARGET_FIELDS))
    if unknown:
        raise ValueError(f"target type '{name}': unknown setting {', '.join(unknown)} "
                         f"(allowed: {', '.join(TARGET_FIELDS)})")
    missing = [f for f in TARGET_FIELDS if f not in props]
    if missing:
        raise ValueError(f"target type '{name}' is missing {', '.join(missing)}")
    where = f"target type '{name}':"
    weight, radius, points = props["weight"], props["radius"], props["points"]
    if not _is_number(weight) or weight < 0:
        raise ValueError(f"{where} weight must be a number, 0 or more, got {weight!r}")
    if not _is_number(radius) or not 0 < radius <= C.TARGET_MARGIN:
        raise ValueError(f"{where} radius must be above 0 and at most TARGET_MARGIN "
                         f"({C.TARGET_MARGIN}), got {radius!r}")
    if not isinstance(points, int) or isinstance(points, bool) or points < 0:
        raise ValueError(f"{where} points must be a whole number, 0 or more, got {points!r}")
    return {
        "weight": float(weight),
        "radius": float(radius),
        "speed": _check_range(props["speed"], f"{where} speed", positive=False),
        "life": _check_range(props["life"], f"{where} life", positive=True),
        "points": points,
        "color": check_color(props["color"], f"{where} color"),
    }


ABILITY_NAMES = ("grow", "ricochet")     # the abilities the game knows how to give
ABILITY_FIELDS = ("glitch_every", "glitch_distance", "duration")


def check_ability_type(name, props):
    """Check one ability target's settings: everything a target type has, plus glitch_every,
    glitch_distance and duration. Returns a clean copy; raises ValueError otherwise."""
    if name not in ABILITY_NAMES:
        raise ValueError(f"unknown ability {name!r}; the abilities are: {', '.join(ABILITY_NAMES)}")
    if not isinstance(props, dict):
        raise ValueError(f"ability '{name}' must be a dict of settings, got {props!r}")
    missing = [f for f in ABILITY_FIELDS if f not in props]
    if missing:
        raise ValueError(f"ability '{name}' is missing {', '.join(missing)}")
    base = check_target_type(name, {k: v for k, v in props.items() if k not in ABILITY_FIELDS})
    where = f"ability '{name}':"
    distance, duration = props["glitch_distance"], props["duration"]
    if not _is_number(distance) or distance < 0:
        raise ValueError(f"{where} glitch_distance must be a number, 0 or more, got {distance!r}")
    if not _is_number(duration) or duration <= 0:
        raise ValueError(f"{where} duration must be a number above 0, got {duration!r}")
    return {**base,
            "glitch_every": _check_range(props["glitch_every"], f"{where} glitch_every", positive=True),
            "glitch_distance": float(distance),
            "duration": float(duration)}


def check_ramp(on, size, speed):
    """Check the difficulty ramp settings. Returns (on, size, speed)."""
    for what, v in (("ramp size", size), ("ramp speed", speed)):
        if not _is_number(v) or v <= 0:
            raise ValueError(f"{what} must be a number above 0, got {v!r}")
    return bool(on), float(size), float(speed)


def _ray_exit(ox, oy, dx, dy):
    """Where a ray from inside the arena leaves it: (distance, set of walls it hits there).
    Usually one wall; two when it lands exactly in a corner."""
    ts = {}
    if dx > 1e-9:
        ts["right"] = (C.ARENA_W - ox) / dx
    elif dx < -1e-9:
        ts["left"] = -ox / dx
    if dy > 1e-9:
        ts["bottom"] = (C.ARENA_H - oy) / dy
    elif dy < -1e-9:
        ts["top"] = -oy / dy
    t = max(0.0, min(ts.values()))
    return t, {wall for wall, tw in ts.items() if tw <= t + 1e-6}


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
        self._place_players()
        for p in self.players:
            self.set_laser_width(p.idx, C.LASER_WIDTHS[min(p.idx, len(C.LASER_WIDTHS) - 1)])
            self.set_pierce(p.idx, C.LASER_PIERCE[min(p.idx, len(C.LASER_PIERCE) - 1)])
            self.set_bounces(p.idx, C.LASER_BOUNCES[min(p.idx, len(C.LASER_BOUNCES) - 1)])
            self.set_laser_color(p.idx, C.LASER_COLORS[min(p.idx, len(C.LASER_COLORS) - 1)])
        self.target_types: dict[str, dict] = {}   # name -> settings; see load_target_types
        self.ramp, self.ramp_size, self.ramp_speed = False, 1.0, 1.0
        self.load_target_types()
        self.ability_types: dict[str, dict] = {}  # name -> settings; see load_ability_types
        self.load_ability_types()
        self.targets: list[Target] = []
        self.pops: list[Pop] = []
        self.spawn_timer = 0.0
        self.ability_timer = 0.0
        self.beams: list[Beam] = []
        # ("shot", idx) / ("target", idx, x, y, points scored, color, kind) / ("streak_up", idx, multiplier)
        # / ("streak_lost", idx, multiplier it had) / ("ability", idx, name, x, y, color)
        # / ("ability_end", idx, name) / ("milestone", idx, score passed) / ("round_start",)
        # / ("round_end",), drained by the caller
        self.events: list[tuple] = []
        self.ended_early = False   # the last round was ended with the end-round key
        self.phase = "ready"            # ready -> playing -> over
        self.time_left = float(round_seconds)

    def _place_players(self):
        """Space the players who share an edge equally along it: player k of m sits at (k+1)/(m+1)
        of the edge, so the gaps to each wall and between players are all the same (solo: the
        middle; two players: one third and two thirds across)."""
        for edge in {p.edge for p in self.players}:
            on_edge = [p for p in self.players if p.edge == edge]
            for k, p in enumerate(on_edge):
                length = edge_length(edge)
                x = length * (k + 1) / (len(on_edge) + 1)
                p.station = min(1.0, max(0.0, (x - C.EDGE_MARGIN) / (length - 2 * C.EDGE_MARGIN)))
                p.slide = p.station
        self.target_bounds = self._reachable_bounds()

    def _reachable_bounds(self):
        """(xlo, xhi, ylo, yhi) for target centres: TARGET_MARGIN inside the walls, and with the
        slide off, also far enough from each blaster's edge that every player can aim at every
        spot without passing AIM_LIMIT (otherwise targets low on the far side are unhittable)."""
        m = C.TARGET_MARGIN
        xlo, xhi, ylo, yhi = m, C.ARENA_W - m, m, C.ARENA_H - m
        if not C.SLIDE:   # with the slide on, a blaster can move closer instead
            reach = math.tan(math.radians(min(C.AIM_LIMIT, 89.0)))
            for p in self.players:
                px, py = p.pos
                if p.edge in ("top", "bottom"):
                    need = max(px - xlo, xhi - px) / reach      # distance from the edge needed
                    if p.edge == "bottom":
                        yhi = min(yhi, C.ARENA_H - need)
                    else:
                        ylo = max(ylo, need)
                else:
                    need = max(py - ylo, yhi - py) / reach
                    if p.edge == "right":
                        xhi = min(xhi, C.ARENA_W - need)
                    else:
                        xlo = max(xlo, need)
        min_room = 4 * C.TARGET_MARGIN        # never squeeze the target area to nothing
        if yhi - ylo < min_room:
            ylo = yhi = C.ARENA_H / 2
            ylo, yhi = ylo - min_room / 2, yhi + min_room / 2
        if xhi - xlo < min_room:
            xlo = xhi = C.ARENA_W / 2
            xlo, xhi = xlo - min_room / 2, xhi + min_room / 2
        return xlo, xhi, ylo, yhi

    @property
    def target_count(self):
        """How many targets are on screen at once: more players, more targets."""
        return C.TARGET_COUNT + (len(self.players) - 1) * C.TARGET_COUNT_PER_EXTRA_PLAYER

    def start(self):
        for p in self.players:
            p.score = p.targets = p.shots = p.hit_shots = p.streak = p.best_streak = 0
            p.cooldown = 0.0
            p.abilities.clear()
        self.beams.clear()
        self.targets.clear()
        self.pops.clear()
        self.spawn_timer = 0.0
        self.ability_timer = self.rng.uniform(*C.ABILITY_SPAWN_EVERY)
        self.time_left = float(self.round_seconds)
        self.phase = "playing"
        self.events.append(("round_start",))

    def ranking(self):
        """Most points first; ties go to the player who needed fewer shots."""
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

    def set_bounces(self, idx, bounces):
        """Set ONE player's own wall bounces per shot (0 to LASER_BOUNCES_MAX). Returns the value set."""
        bounces = min(int(C.LASER_BOUNCES_MAX), max(0, int(bounces)))
        self.players[idx].bounces = bounces
        return bounces

    def change_bounces(self, idx, steps):
        """One more (steps > 0) or fewer (steps < 0) bounce per step for one player."""
        return self.set_bounces(idx, self.players[idx].bounces + steps)

    def set_laser_color(self, idx, color):
        """Set ONE player's laser color: an (R, G, B) tuple with values 0-255, or None for
        the player's own color. Other players keep their own. Returns the color set."""
        if color is not None:
            color = check_color(color, "laser color")
        self.players[idx].laser_color = color
        return color

    def set_pierce(self, idx, on):
        """Turn piercing on or off for ONE player's laser; other players keep their own."""
        self.players[idx].pierce = bool(on)

    # ---- target types ------------------------------------------------------
    def load_target_types(self, types=None, ramp=None):
        """Replace ALL target types and the difficulty ramp. Defaults: config.TARGET_TYPES
        and config.TARGET_RAMP / _SIZE / _SPEED (read now, so an edited config is picked up).
        `ramp` is (on, size, speed). Everything is checked first: on an error, a ValueError
        explains it and nothing changes."""
        types = C.TARGET_TYPES if types is None else types
        if ramp is None:
            ramp = (C.TARGET_RAMP, C.TARGET_RAMP_SIZE, C.TARGET_RAMP_SPEED)
        if not isinstance(types, dict) or not types:
            raise ValueError("target types must be a dict with at least one type")
        checked = {name: check_target_type(name, props) for name, props in types.items()}
        ramp = check_ramp(*ramp)
        self.target_types = checked
        self.ramp, self.ramp_size, self.ramp_speed = ramp

    def set_target_type(self, name, **settings):
        """Change one target type, or add a new one, while the game runs. Only the settings
        given change, e.g. set_target_type("small", points=5, speed=(100, 180)). A new type
        needs all of: weight, radius, speed, life, points, color. Set weight=0 to stop a
        type appearing. Applies to targets that appear from now on. Returns its settings."""
        merged = {**self.target_types.get(name, {}), **settings}
        self.target_types[name] = check_target_type(name, merged)
        return dict(self.target_types[name])

    def load_ability_types(self, types=None):
        """Replace ALL ability targets (default: config.ABILITY_TYPES). Everything is checked
        first: on an error, a ValueError explains it and nothing changes."""
        types = C.ABILITY_TYPES if types is None else types
        if not isinstance(types, dict):
            raise ValueError("ability types must be a dict")
        self.ability_types = {name: check_ability_type(name, props) for name, props in types.items()}

    def set_ability_type(self, name, **settings):
        """Change one ability target while the game runs, e.g. set_ability_type("grow", glitch_distance=120).
        Applies to ability targets that appear from now on. Returns its settings."""
        merged = {**self.ability_types.get(name, {}), **settings}
        self.ability_types[name] = check_ability_type(name, merged)
        return dict(self.ability_types[name])

    def set_ramp(self, on=None, size=None, speed=None):
        """Change the difficulty ramp; anything left as None keeps its current value."""
        self.ramp, self.ramp_size, self.ramp_speed = check_ramp(
            self.ramp if on is None else on,
            self.ramp_size if size is None else size,
            self.ramp_speed if speed is None else speed)

    @property
    def round_progress(self):
        """0.0 when the round starts, 1.0 when the timer runs out."""
        if self.round_seconds <= 0:
            return 1.0
        return min(1.0, max(0.0, 1.0 - self.time_left / self.round_seconds))

    def ramp_multipliers(self):
        """(size, speed) multipliers for a target that appears now."""
        if not self.ramp:
            return 1.0, 1.0
        f = self.round_progress
        return 1.0 + (self.ramp_size - 1.0) * f, 1.0 + (self.ramp_speed - 1.0) * f

    @property
    def final_rush(self):
        """True in the last config.FINAL_RUSH_SECONDS of a round."""
        return self.phase == "playing" and 0 < self.time_left <= C.FINAL_RUSH_SECONDS

    def pick_target_type(self):
        """A random type name, chosen by weight; None if every weight is 0. During the
        final rush only config.FINAL_RUSH_TYPES can be picked (all types if none of them can)."""
        names = [n for n, t in self.target_types.items() if t["weight"] > 0]
        if self.final_rush:
            names = [n for n in names if n in C.FINAL_RUSH_TYPES] or names
        if not names:
            return None
        return self.rng.choices(names, weights=[self.target_types[n]["weight"] for n in names])[0]

    def spawn_target(self, kind=None):
        """Add a target now: of type `kind`, or a random one picked by weight.
        Returns the new Target, or None when no type has a weight above 0."""
        if kind is None:
            kind = self.pick_target_type()
            if kind is None:
                return None
        elif kind not in self.target_types:
            raise ValueError(f"unknown target type {kind!r}; the types are: {', '.join(self.target_types)}")
        tt = self.target_types[kind]
        size_x, speed_x = self.ramp_multipliers()
        if self.final_rush:
            speed_x *= C.FINAL_RUSH_SPEED
        radius = max(min(C.TARGET_MIN_RADIUS, tt["radius"]), tt["radius"] * size_x)
        xlo, xhi, ylo, yhi = self.target_bounds
        for _ in range(30):  # keep new targets from overlapping existing ones
            x, y = self.rng.uniform(xlo, xhi), self.rng.uniform(ylo, yhi)
            if all(math.hypot(x - t.x, y - t.y) > 1.5 * (radius + t.radius) for t in self.targets):
                break
        speed = self.rng.uniform(*tt["speed"]) * speed_x
        angle = self.rng.uniform(0, 2 * math.pi)
        target = Target(x, y, speed * math.cos(angle), speed * math.sin(angle),
                        self.rng.uniform(*tt["life"]), radius, tt["points"], tt["color"], kind)
        self.targets.append(target)
        return target

    def spawn_ability(self, kind=None):
        """Add an ability target now, at a random spot along the top of the target area, heading
        down into the arena. `kind` is an ability name, or None for a random one by weight.
        Returns the new Target, or None if no ability has a weight above 0."""
        if kind is None:
            names = [n for n, t in self.ability_types.items() if t["weight"] > 0]
            if not names:
                return None
            kind = self.rng.choices(names, weights=[self.ability_types[n]["weight"] for n in names])[0]
        elif kind not in self.ability_types:
            raise ValueError(f"unknown ability {kind!r}; the abilities are: {', '.join(self.ability_types)}")
        at = self.ability_types[kind]
        xlo, xhi, ylo, _ = self.target_bounds
        speed = self.rng.uniform(*at["speed"])
        angle = self.rng.uniform(math.radians(25), math.radians(155))    # downward (y grows down)
        target = Target(self.rng.uniform(xlo, xhi), ylo, speed * math.cos(angle), speed * math.sin(angle),
                        self.rng.uniform(*at["life"]), at["radius"], at["points"], at["color"], kind,
                        ability=kind, duration=at["duration"], glitch_every=at["glitch_every"],
                        glitch_distance=at["glitch_distance"],
                        glitch_timer=self.rng.uniform(*at["glitch_every"]))
        self.targets.append(target)
        return target

    def _glitch(self, t):
        """Teleport t glitch_distance px in a random direction, staying inside the target area."""
        xlo, xhi, ylo, yhi = self.target_bounds
        d = t.glitch_distance
        for _ in range(12):   # a random direction that lands inside; near a wall, some do not
            a = self.rng.uniform(0, 2 * math.pi)
            x, y = t.x + d * math.cos(a), t.y + d * math.sin(a)
            if xlo <= x <= xhi and ylo <= y <= yhi:
                break
        t.ghost, t.ghost_age = (t.x, t.y), 0.0
        t.x, t.y = min(xhi, max(xlo, x)), min(yhi, max(ylo, y))
        t.glitch_timer = self.rng.uniform(*t.glitch_every)

    def _give_ability(self, p, name, seconds):
        """p gets the ability for `seconds` (another pickup of the same kind restarts the time)."""
        p.abilities[name] = max(p.abilities.get(name, 0.0), seconds)

    def _trace(self, p):
        """Work out which targets p's laser would hit and the path the beam takes.

        Used for real shots and for the aim guide, so the preview always matches
        what a shot would do. Returns (hits, path): `hits` lists the targets popped
        in the order the beam reaches them, and `path` is the beam's corners from the
        muzzle to where it ends. Other players' blasters never block it.

        The beam has p's width: it touches a target when the target's center is
        within (target radius + half the beam width) of the beam's center line.
        A piercing beam hits EVERY target it touches; a normal beam stops at the first.
        The beam bounces off the walls like a mirror, up to p.total_bounces times (the player's
        own bounces plus RICOCHET_BOUNCES with the "ricochet" ability), the players' own wall included (blasters never block a beam,
        so it just passes over them). A target is hit at most once per shot.
        """
        ox, oy = p.pos
        dx, dy = p.direction
        reach = p.beam_width / 2
        bounces = p.total_bounces
        path, hits, seen = [(ox, oy)], [], set()
        for leg in range(bounces + 1):
            t_wall, walls = _ray_exit(ox, oy, dx, dy)
            touched = []
            for tg in self.targets:
                if id(tg) in seen:
                    continue
                t = _ray_circle_t(ox, oy, dx, dy, tg.x, tg.y, tg.radius + reach)
                if t is not None and t < t_wall:
                    touched.append((t, tg))
            touched.sort(key=lambda pair: pair[0])
            if touched and not p.pierce:               # a normal beam stops at the first target
                t_hit, first = touched[0]
                hits.append(first)
                path.append((ox + dx * t_hit, oy + dy * t_hit))
                return hits, path
            for _, tg in touched:
                hits.append(tg)
                seen.add(id(tg))
            ox, oy = ox + dx * t_wall, oy + dy * t_wall
            path.append((ox, oy))
            if leg == bounces:                         # out of bounces
                break
            if walls & {"left", "right"}:
                dx = -dx
            if walls & {"top", "bottom"}:
                dy = -dy
        return hits, path

    def end_round(self, early=False):
        """Finish the round now: the timer ran out, or a player ended it early (early=True)."""
        if self.phase != "playing":
            return
        self.ended_early = early
        self.time_left = 0.0
        self.phase = "over"
        self.events.append(("round_end",))

    def aim_line(self, p):
        """Where p's laser would start and end if it fired right now: (x0, y0, x1, y1, will_hit)."""
        hits, path = self._trace(p)
        return (*path[0], *path[-1], bool(hits))

    def aim_path(self, p):
        """The whole path p's laser would take (with any ricochets): (points, will_hit)."""
        hits, path = self._trace(p)
        return path, bool(hits)

    def aim_hits(self, p):
        """The targets p's laser would pop if it fired right now."""
        return self._trace(p)[0]

    def _update_targets(self, dt):
        xlo, xhi, ylo, yhi = self.target_bounds   # targets bounce inside the reachable area
        for t in self.targets:
            t.age += dt
            t.x += t.vx * dt
            t.y += t.vy * dt
            if not xlo <= t.x <= xhi:
                t.x = min(xhi, max(xlo, t.x))
                t.vx = -t.vx
            if not ylo <= t.y <= yhi:
                t.y = min(yhi, max(ylo, t.y))
                t.vy = -t.vy
            if t.ability and t.glitch_distance > 0:   # glitch_distance 0: no glitching
                t.ghost_age += dt
                t.glitch_timer -= dt
                if t.glitch_timer <= 0:
                    self._glitch(t)
        self.targets = [t for t in self.targets if t.age < t.life]
        # Ability targets do not count toward TARGET_COUNT; they have their own timer.
        if sum(1 for t in self.targets if not t.ability) < self.target_count:
            self.spawn_timer -= dt
            if self.spawn_timer <= 0:
                self.spawn_target()
                self.spawn_timer = C.TARGET_SPAWN_DELAY
        if C.ABILITIES:
            self.ability_timer -= dt
            if self.ability_timer <= 0:
                if sum(1 for t in self.targets if t.ability) < C.ABILITY_MAX_ON_SCREEN:
                    self.spawn_ability()
                self.ability_timer = self.rng.uniform(*C.ABILITY_SPAWN_EVERY)

    def update(self, dt, states: list[ControllerState]):
        for p, s in zip(self.players, states):
            # With the slide switched off, a blaster stays at its station (see _place_players).
            p.slide = min(1.0, max(0.0, s.slide)) if C.SLIDE else p.station
            p.aim = min(C.AIM_LIMIT, max(-C.AIM_LIMIT, s.aim))

        playing = self.phase == "playing"
        if playing:
            self.time_left -= dt
            if self.time_left <= 0:
                self.end_round()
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
        for p in self.players:   # abilities run out
            for name in list(p.abilities):
                p.abilities[name] -= dt
                if p.abilities[name] <= 0:
                    del p.abilities[name]
                    self.events.append(("ability_end", p.idx, name))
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
            hits, path = self._trace(p)
            (x0, y0), (x1, y1) = path[0], path[-1]
            self.beams.append(Beam(p.idx, p.beam_color, x0, y0, x1, y1, bool(hits), p.beam_width, p.pierce,
                                   path=tuple(path), shot=p.shots))
            self.events.append(("shot", p.idx))
            if hits:
                p.hit_shots += 1
                # The streak counts shots, not targets: a piercing shot through three
                # targets is +1, and all three score at the new multiplier.
                level = p.multiplier
                p.streak += 1
                p.best_streak = max(p.best_streak, p.streak)
                if p.multiplier > level:
                    self.events.append(("streak_up", p.idx, p.multiplier))
            elif p.streak:
                if p.multiplier > 1:
                    self.events.append(("streak_lost", p.idx, p.multiplier))
                p.streak = 0
            for target in hits:
                claims.setdefault(id(target), (target, []))[1].append(p)

        for target, shooters in claims.values():
            winner = self.rng.choice(shooters)
            self.targets.remove(target)
            self.pops.append(Pop(target.x, target.y, target.radius, target.color, ability=target.ability))
            if target.ability:   # a power-up: gives an ability, counts toward the streak, scores its points
                self._give_ability(winner, target.ability, target.duration)
                self.events.append(("ability", winner.idx, target.ability, target.x, target.y, target.color))
                self._add_score(winner, target.points * winner.multiplier)
                continue
            points = target.points * winner.multiplier
            winner.targets += 1
            self.events.append(("target", winner.idx, target.x, target.y, points, target.color, target.kind))
            self._add_score(winner, points)

    def _add_score(self, p, points):
        """Add points to p's score, with a ("milestone", idx, m) event for each SCORE_MILESTONES
        value it passes."""
        before = p.score
        p.score += points
        for m in sorted(C.SCORE_MILESTONES):
            if before < m <= p.score:
                self.events.append(("milestone", p.idx, m))
