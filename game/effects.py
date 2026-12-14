"""Visual feedback: particles, floating "+N" points text, screen shake and flashes.
Like audio, it reacts to the simulation's events; the rules never touch it.
"""

import math
import random
from dataclasses import dataclass

import pygame

from . import config as C
from . import hud

BG = (13, 17, 28)


def _fade(color, f):
    """Blend color toward the background; f=0 is full color, f=1 is invisible."""
    return tuple(int(c + (b - c) * f) for c, b in zip(color, BG))


def _mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


# Fire colours from the hottest (newest flame / top of the text) to the coolest.
FIRE = ((255, 245, 170), (255, 200, 60), (255, 120, 25), (215, 45, 20))


def _fire_mix(t):
    t = min(1.0, max(0.0, t)) * (len(FIRE) - 1)
    i = min(int(t), len(FIRE) - 2)
    return _mix(FIRE[i], FIRE[i + 1], t - i)


_FIRE_STEPS = 255
_FIRE_TABLE = [_fire_mix(i / _FIRE_STEPS) for i in range(_FIRE_STEPS + 1)]   # worked out once


def _fire_color(t):
    """A colour along FIRE for t from 0 (hottest) to 1 (coolest)."""
    return _FIRE_TABLE[int(min(1.0, max(0.0, t)) * _FIRE_STEPS)]


# The round bottom of a flame: points on a unit half-circle (worked out once, not per flame).
_FLAME_ROUND = [(math.cos(i * math.pi / 6), math.sin(i * math.pi / 6)) for i in range(7)]


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    size: float
    color: tuple
    age: float = 0.0
    fire: bool = False       # a flame: rises, shrinks and cools from yellow to red


@dataclass
class Popup:
    x: float
    y: float
    text: str
    color: tuple
    life: float = 0.8
    age: float = 0.0
    size: int = 28           # font size
    sub: str = ""            # an optional smaller line under the text
    punch: bool = False      # pops in big and settles (for callouts)
    fire: float = 0.0        # flame strength for fiery callouts (0 = plain text)
    width: float = 0.0       # drawn width, so flames can rise along the whole word
    embers: float = 0.0      # flames owed (spawned a few per frame)
    pop_in: float = 0.0      # starts this much bigger and settles in 0.12 s (hit numbers)
    img: object = None       # the text as drawn (with its outline), kept while its size holds
    img_size: int = 0
    sub_img: object = None
    slot: tuple = ()         # (kind, player): a new popup in the same slot replaces the old one
    rise: float = 40.0       # px/s it drifts up (0 for banners that stay put)


@dataclass
class Gain:
    """A "+N" that floats up beside a player's in-arena score when it grows."""
    idx: int
    points: int
    age: float = 0.0
    life: float = 0.75


class Effects:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.particles: list[Particle] = []
        self.popups: list[Popup] = []
        self.shake = 0.0            # current shake strength in px
        self.flash = 0.0            # 0..1 screen flash strength
        self.flash_color = (255, 255, 255)
        self._flash_surface = None
        self._shades = {}           # fire-text gradients, reused: (width, height, flicker step) -> Surface
        self._rush = False          # whether the final rush was on last frame (to announce it once)
        self.leader = None          # with 2+ players: idx of the player strictly in the lead, else None
        self.lead_pop = 0.0         # 1 just after the lead changed hands, fading to 0 (the crown pops)
        # The in-arena score (see hud.py): what it shows counts up toward the real score.
        self.shown: dict[int, float] = {}   # player idx -> score shown right now
        self.bump: dict[int, float] = {}    # player idx -> 1 just after a gain, fading to 0
        self.gains: list[Gain] = []
        self._real: dict[int, int] = {}     # player idx -> real score last frame

    # ---- reacting to the game ------------------------------------------
    def handle(self, events, game):
        self._track_scores(game)
        rush, self._rush = self._rush, game.phase == "playing" and game.final_rush
        if not C.EFFECTS:
            return
        if self._rush and not rush and game.round_seconds > C.FINAL_RUSH_SECONDS and C.ROUND_BANNERS:
            self._banner("FINAL RUSH!", (255, 170, 60), life=1.7, size=86, sub="FASTER TARGETS", fire=1.0)
            self.flash_screen((255, 140, 40), 0.22)
            self.add_shake(C.SHAKE_SHOT)
        for event in events:
            kind = event[0]
            if kind == "shot":
                self.add_shake(C.SHAKE_SHOT)
            elif kind == "target":
                _, idx, x, y, points, color, *rest = event
                self.burst(x, y, color, min(60, 18 + 6 * max(0, points // 100 - 1)))   # bigger bursts for pricier hits
                # The points, outlined so they read over anything, bigger when worth more, with
                # the streak multiplier under them when there is one ("+300" / "x3").
                base = game.target_types.get(rest[0], {}).get("points", 0) if rest else 0
                mult = points // base if base else 1
                self.popups.append(Popup(x, y - 30, f"+{points:,}", _mix(game.players[idx].color, (255, 255, 255), 0.3),
                                         size=28 if points < 200 else (32 if points < 500 else 38),
                                         sub=f"x{mult}" if mult > 1 else "", pop_in=0.4))
                self.add_shake(C.SHAKE_HIT)
            elif kind == "streak_up":
                _, idx, mult = event
                p = game.players[idx]
                x, y = hud.callout_spot(p, 0)
                callout = C.STREAK_CALLOUTS.get(mult)
                if callout:
                    self._callout(Popup(x, y, callout, p.color, life=1.4, size=44,
                                        sub=f"x{mult} STREAK", punch=True,
                                        fire=C.FIRE_TEXT * (0.3 + 0.3 * (mult - 1)), slot=("streak", idx)))
                else:
                    self._callout(Popup(x, y, f"x{mult} STREAK!", p.color, life=1.2, slot=("streak", idx)))
            elif kind == "milestone":
                _, idx, score = event
                p = game.players[idx]
                x, y = hud.callout_spot(p, 1)
                callout = C.MILESTONE_CALLOUTS.get(score, f"{score:,}!")
                self._callout(Popup(x, y, callout, p.color, life=1.8, size=52, sub=f"{score:,} POINTS",
                                    punch=True, fire=C.FIRE_TEXT * 1.0, slot=("milestone", idx)))
                self.flash_screen(p.color, 0.25)
            elif kind == "streak_lost":
                _, idx, mult = event
                x, y = hud.callout_spot(game.players[idx], 0)
                self._callout(Popup(x, y, f"x{mult} lost", (130, 140, 165), life=0.9, slot=("streak", idx)))
            elif kind == "ability":
                _, idx, name, x, y, color = event
                self.burst(x, y, color, 40)
                label = {"grow": "LASER UP!", "ricochet": "RICOCHET!"}.get(name, name.upper() + "!")
                self.popups.append(Popup(x, y - 30, label, color, life=1.1))
                self.flash_screen(color, 0.2)
                self.add_shake(C.SHAKE_HIT)
            elif kind == "ability_end":
                _, idx, name = event
                x, y = self._near_blaster(game.players[idx])
                self.popups.append(Popup(x, y, f"{name} ended", (130, 140, 165), life=0.9))
            elif kind == "round_start" and C.ROUND_BANNERS:
                self._banner("GO!", (255, 255, 255), life=0.9, size=130)
            elif kind == "round_end":
                self.flash_screen((255, 255, 255), 0.5)

    def _banner(self, text, color, life, size, sub="", fire=0.0):
        """A big announcement that punches in mid-arena and stays put while it fades."""
        self._callout(Popup(C.ARENA_W / 2, C.ARENA_H * 0.42, text, color, life=life, size=size, sub=sub,
                            punch=True, fire=fire, slot=("banner",), rise=0.0))

    def _callout(self, popup):
        """Show a callout, replacing the one already in its slot (so "x3 lost" never lands on top
        of the "ON FIRE!" it cancels)."""
        self.popups = [p for p in self.popups if p.slot != popup.slot]
        self.popups.append(popup)

    def _track_scores(self, game):
        """Notice each player's score growing (for the count-up and the "+N"). A score that
        went down means a new game: the display jumps straight to it. Also who leads."""
        ranked = sorted(game.players, key=lambda q: -q.score)
        leader = ranked[0].idx if len(ranked) > 1 and ranked[0].score > ranked[1].score else None
        if leader is not None and leader != self.leader:
            self.lead_pop = 1.0
        self.leader = leader
        for p in game.players:
            before = self._real.get(p.idx)
            self._real[p.idx] = p.score
            if before is None or p.score < before:
                self.shown[p.idx] = float(p.score)
                self.gains = [g for g in self.gains if g.idx != p.idx]
            elif p.score > before:
                last = next((g for g in reversed(self.gains) if g.idx == p.idx), None)
                if last and last.age < 0.2:     # hits close together add up into one "+N"
                    last.points += p.score - before
                    last.age = min(last.age, 0.1)
                else:
                    self.gains.append(Gain(p.idx, p.score - before))
                self.bump[p.idx] = 1.0

    @staticmethod
    def _near_blaster(p):
        """A spot just inside the arena in front of player p (for "grow ended" and the like)."""
        x, y = p.pos
        cx, cy = C.ARENA_W / 2, C.ARENA_H / 2
        d = math.hypot(cx - x, cy - y) or 1.0
        return x + (cx - x) / d * 90, y + (cy - y) / d * 90

    def burst(self, x, y, color, count):
        for _ in range(count):
            angle = self.rng.uniform(0, 2 * math.pi)
            speed = self.rng.uniform(60, 260)
            self.particles.append(Particle(x, y, math.cos(angle) * speed, math.sin(angle) * speed,
                                           self.rng.uniform(0.3, 0.7), self.rng.uniform(2, 5), color))

    def _flames(self, pop, dt):
        """Flames rising off a fiery callout, all along the word."""
        pop.embers += 160 * pop.fire * dt
        width = pop.width or pop.size * len(pop.text) * 0.55
        while pop.embers >= 1:
            pop.embers -= 1
            x = pop.x + self.rng.uniform(-0.48, 0.48) * width
            y = pop.y - self.rng.uniform(0.0, 0.4) * pop.size          # from the top half of the letters
            self.particles.append(Particle(x, y, self.rng.uniform(-20, 20), -self.rng.uniform(90, 200),
                                           self.rng.uniform(0.35, 0.75),
                                           self.rng.uniform(5, 11) * (0.6 + 0.4 * pop.fire), FIRE[1], fire=True))

    def add_shake(self, amount):
        self.shake = max(self.shake, amount)

    def flash_screen(self, color, strength):
        self.flash_color = color
        self.flash = max(self.flash, strength)

    # ---- per frame -------------------------------------------------------
    def update(self, dt):
        for p in self.particles:
            p.age += dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            drag = max(0.0, 1.0 - 3.0 * dt)
            p.vx *= drag
            p.vy *= drag
        self.particles = [p for p in self.particles if p.age < p.life]
        for pop in self.popups:
            pop.age += dt
            pop.y -= pop.rise * dt
            if pop.fire > 0 and pop.age < pop.life * 0.8:
                self._flames(pop, dt)
        self.popups = [pop for pop in self.popups if pop.age < pop.life]
        self.shake = max(0.0, self.shake - C.SHAKE_DECAY * dt)
        self.flash = max(0.0, self.flash - 2.5 * dt)
        self.lead_pop = max(0.0, self.lead_pop - 3.0 * dt)
        for idx, real in self._real.items():   # the in-arena score counts up toward the real one
            shown = self.shown.get(idx, float(real))
            if shown < real:
                shown = min(float(real), shown + max((real - shown) * 10 * dt, 600 * dt))
            self.shown[idx] = shown
            self.bump[idx] = max(0.0, self.bump.get(idx, 0.0) - 2.5 * dt)
        for g in self.gains:
            g.age += dt
        self.gains = [g for g in self.gains if g.age < g.life]

    def shake_offset(self):
        if not C.EFFECTS or self.shake <= 0:
            return (0, 0)
        return (int(self.rng.uniform(-self.shake, self.shake)),
                int(self.rng.uniform(-self.shake, self.shake)))

    # ---- drawing (called by Renderer) -------------------------------------
    def draw(self, renderer):
        """Particles and popups, in arena space, on the renderer's canvas."""
        if not C.EFFECTS:
            return
        for p in self.particles:
            f = p.age / p.life
            if p.fire:
                self._draw_flame(renderer, p, f)
                continue
            r = max(1, int(p.size * (1 - f)))
            pygame.draw.circle(renderer.screen, _fade(p.color, f * 0.8), renderer.to_screen(p.x, p.y), r)
        for pop in self.popups:
            f = pop.age / pop.life
            x, y = renderer.to_screen(pop.x, pop.y)
            size = pop.size
            if pop.punch:                      # starts 60% bigger and snaps down in 0.15 s
                size = round(pop.size * (1 + 0.6 * max(0.0, 1 - pop.age / 0.15)))
            elif pop.pop_in:
                size = round(pop.size * (1 + pop.pop_in * max(0.0, 1 - pop.age / 0.12)))
            alpha = int(255 * (1 - f * f))     # stays solid, then fades out at the end
            if pop.fire > 0:
                pop.width = self._draw_fire_text(renderer, pop, size, f, (x, y))
            else:
                if pop.img is None or pop.img_size != size:
                    pop.img, pop.img_size = renderer.outlined_text(pop.text, size, pop.color), size
                pop.img.set_alpha(alpha)
                renderer.screen.blit(pop.img, pop.img.get_rect(center=(x, y)))
            if pop.sub:
                if pop.sub_img is None:
                    sub_color = pop.color if pop.fire > 0 else (230, 235, 245)   # whose it is, under the flames
                    pop.sub_img = renderer.outlined_text(pop.sub, max(14, pop.size // 2), sub_color)
                pop.sub_img.set_alpha(alpha)
                renderer.screen.blit(pop.sub_img, pop.sub_img.get_rect(center=(x, y + pop.size * 0.75)))

    @staticmethod
    def _flame_points(x, y, r, lean):
        """A teardrop: round at the bottom, pointed at the top (leaning with the flame's drift)."""
        pts = [(x + cx * r, y + sy * r) for cx, sy in _FLAME_ROUND]
        return pts + [(x + lean, y - r * 2.6)]

    def _draw_flame(self, renderer, p, f):
        """A flame tongue that cools from yellow-white to red and shrinks as it rises."""
        r = p.size * (1 - 0.75 * f)
        if r < 1:
            return
        x, y = renderer.to_screen(p.x, p.y)
        lean = p.vx * 0.08 + math.sin((p.age + p.x) * 18) * r * 0.3        # flickers side to side
        outer = _fade(_fire_color(0.3 + f * 0.9), max(0.0, f - 0.55) * 2.2)
        pygame.draw.polygon(renderer.screen, outer, self._flame_points(x, y, r, lean))
        if f < 0.6:                                                        # a hot core
            core = _fire_color(f * 0.5)
            pygame.draw.polygon(renderer.screen, core, self._flame_points(x, y + r * 0.25, r * 0.5, lean * 0.6))

    def _draw_fire_text(self, renderer, pop, size, f, center):
        """Text that burns: a flickering red-orange glow behind letters shaded from yellow at
        the top to red at the bottom. Returns its width."""
        font = renderer.font(size)
        alpha = int(255 * (1 - f))
        glow = font.render(pop.text, True, _fire_color(0.85 + 0.15 * self.rng.random()))
        glow.set_alpha(int(alpha * 0.7))
        rect = glow.get_rect(center=center)
        spread = 2 + int(2 * pop.fire)
        for dx, dy in ((-spread, 0), (spread, 0), (0, -spread), (0, spread)):
            renderer.screen.blit(glow, rect.move(dx + self.rng.randint(-1, 1), dy - self.rng.randint(0, 2)))
        letters = font.render(pop.text, True, (255, 255, 255))
        letters.blit(self._fire_shade(letters.get_size(), self.rng.randint(-4, 4)), (0, 0),
                     special_flags=pygame.BLEND_RGBA_MULT)
        letters.set_alpha(alpha)
        renderer.screen.blit(letters, letters.get_rect(center=center).move(0, -self.rng.randint(0, 1)))
        return rect.width

    def _fire_shade(self, size, step):
        """Yellow at the top to red at the bottom, nudged up or down by a flicker step (-4..4).
        Built once per size and step, then reused."""
        key = (*size, step)
        shade = self._shades.get(key)
        if shade is None:
            if len(self._shades) > 80:
                self._shades.clear()
            w, h = size
            shade = self._shades[key] = pygame.Surface(size, pygame.SRCALPHA)
            for row in range(h):
                shade.fill((*_fire_color(row / h * 0.9 + step * 0.02), 255), pygame.Rect(0, row, w, 1))
        return shade

    def draw_flash(self, surface):
        """Full-screen color flash, drawn last on the real display."""
        if not C.EFFECTS or self.flash <= 0.01:
            return
        if self._flash_surface is None or self._flash_surface.get_size() != surface.get_size():
            self._flash_surface = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        self._flash_surface.fill((*self.flash_color, int(255 * min(1.0, self.flash))))
        surface.blit(self._flash_surface, (0, 0))
