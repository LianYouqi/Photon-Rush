"""Visual feedback: particles, floating "+N" points text, screen shake and flashes.
Like audio, it reacts to the simulation's events; the rules never touch it.
"""

import math
import random
from dataclasses import dataclass

import pygame

from . import config as C

BG = (13, 17, 28)


def _fade(color, f):
    """Blend color toward the background; f=0 is full color, f=1 is invisible."""
    return tuple(int(c + (b - c) * f) for c, b in zip(color, BG))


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


@dataclass
class Popup:
    x: float
    y: float
    text: str
    color: tuple
    life: float = 0.8
    age: float = 0.0


class Effects:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.particles: list[Particle] = []
        self.popups: list[Popup] = []
        self.shake = 0.0            # current shake strength in px
        self.flash = 0.0            # 0..1 screen flash strength
        self.flash_color = (255, 255, 255)
        self._flash_surface = None

    # ---- reacting to the game ------------------------------------------
    def handle(self, events, game):
        if not C.EFFECTS:
            return
        for event in events:
            kind = event[0]
            if kind == "shot":
                self.add_shake(C.SHAKE_SHOT)
            elif kind == "target":
                _, idx, x, y, points, color, *_ = event
                self.burst(x, y, color, min(60, 18 + 6 * max(0, points // 100 - 1)))   # bigger bursts for pricier hits
                self.popups.append(Popup(x, y - 30, f"+{points:,}", game.players[idx].color))
                self.add_shake(C.SHAKE_HIT)
            elif kind == "streak_up":
                _, idx, mult = event
                p = game.players[idx]
                x, y = self._near_blaster(p)
                self.popups.append(Popup(x, y, f"x{mult} STREAK!", p.color, life=1.2))
            elif kind == "streak_lost":
                _, idx, mult = event
                x, y = self._near_blaster(game.players[idx])
                self.popups.append(Popup(x, y, f"x{mult} lost", (130, 140, 165), life=0.9))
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
            elif kind == "round_end":
                self.flash_screen((255, 255, 255), 0.5)

    @staticmethod
    def _near_blaster(p):
        """A spot just inside the arena in front of player p, for their streak messages."""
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
            pop.y -= 40 * dt
        self.popups = [pop for pop in self.popups if pop.age < pop.life]
        self.shake = max(0.0, self.shake - C.SHAKE_DECAY * dt)
        self.flash = max(0.0, self.flash - 2.5 * dt)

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
            r = max(1, int(p.size * (1 - f)))
            pygame.draw.circle(renderer.screen, _fade(p.color, f * 0.8),
                               renderer.to_screen(p.x, p.y), r)
        for pop in self.popups:
            f = pop.age / pop.life
            renderer.text(pop.text, 28, _fade(pop.color, f), center=renderer.to_screen(pop.x, pop.y))

    def draw_flash(self, surface):
        """Full-screen color flash, drawn last on the real display."""
        if not C.EFFECTS or self.flash <= 0.01:
            return
        if self._flash_surface is None or self._flash_surface.get_size() != surface.get_size():
            self._flash_surface = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        self._flash_surface.fill((*self.flash_color, int(255 * min(1.0, self.flash))))
        surface.blit(self._flash_surface, (0, 0))
