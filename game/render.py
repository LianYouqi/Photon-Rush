"""Drawing for the arena, HUD and overlays."""

import math
import random

import pygame

from input.controller import KEYMAPS

from . import config as C
from . import hud
from .model import INWARD, Game, Player

BG = (13, 17, 28)
PANEL = (22, 28, 44)
GRID = (28, 36, 56)
BORDER = (70, 82, 110)
TEXT = (230, 235, 245)
DIM = (130, 140, 165)
RED = (255, 90, 90)
ARENA_BG = (16, 21, 34)
HEAT = ((215, 45, 20), (255, 120, 25), (255, 200, 60), (255, 245, 170))   # a streak's glow, coolest first

# Unit-sized outlines, pointing along +x so they can be rotated to face inward.
SHAPES = {
    "square": [(-1, -1), (1, -1), (1, 1), (-1, 1)],
    "triangle": [(1.2, 0), (-0.8, -1.0), (-0.8, 1.0)],
    "diamond": [(1.25, 0), (0, 1.25), (-1.25, 0), (0, -1.25)],
}


def lerp(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def lighten(c, t=0.45):
    return lerp(c, (255, 255, 255), t)


def draw_bullseye(surf, color, center, r):
    """A target: rings of its color and white."""
    for frac, c in ((1.0, color), (0.68, TEXT), (0.4, color), (0.14, TEXT)):
        pygame.draw.circle(surf, c, center, max(1, int(r * frac)))


def points_label(n):
    return f"{n:,} point{'' if n == 1 else 's'}"   # 14800 -> "14,800 points"


def draw_shape(surf, shape, color, center, r, facing=0.0, outline=True, width=0):
    cx, cy = center
    if shape == "circle":
        pygame.draw.circle(surf, color, center, r, width)
        if outline and width == 0:
            pygame.draw.circle(surf, lighten(color), center, r, 3)
        return
    a = math.radians(facing)
    ca, sa = math.cos(a), math.sin(a)
    pts = [(cx + (x * ca - y * sa) * r, cy + (x * sa + y * ca) * r) for x, y in SHAPES[shape]]
    pygame.draw.polygon(surf, color, pts, width)
    if outline and width == 0:
        pygame.draw.polygon(surf, lighten(color), pts, 3)


class Renderer:
    OVERLAY_PAD = 40

    def __init__(self, screen):
        # Everything is drawn onto an off-screen canvas, then copied to the real
        # display; that copy is where screen shake and flashes are applied.
        self.display = screen
        self.screen = pygame.Surface(screen.get_size())
        self._effects = None
        self.admin = False       # App sets this: show the admin keys and the ADMIN tag
        self._mode_index = 0
        self.fonts = {}
        # Covers the arena plus the blasters that stick out past its edges.
        self.overlay = pygame.Surface((C.ARENA_W + 2 * self.OVERLAY_PAD, C.ARENA_H + 2 * self.OVERLAY_PAD), pygame.SRCALPHA)
        self.t = 0.0
        self._notice, self._notice_until = "", 0.0
        self.board = None   # leaderboard to show, set by App each frame (see App.board_view)
        self.inputs = None  # per player: None (keyboard) or a blaster's (state, words); set by App
        self._border, self._border_key = None, None   # the arena's neon frame, built once per size
        self._hot_border = None                       # its white-hot version for the final rush
        self._counts = {}                             # countdown numbers, reused: (text, size, colour)
        self._phase = None                            # last frame's phase, to notice a round ending
        self._over_t = 0.0                            # seconds since the results appeared
        self._confetti = []                           # [x, y, vx, vy, angle, spin, size, colour]
        self._dt = 0.0
        self._grid, self._grid_key = None, None       # the arena's background grid, built once per size
        self._texts = {}   # rendered text, reused: (text, size, colour) -> Surface (see text())
        self._glows = {}   # soft additive glows, reused: (colour, radius, strength step) -> Surface
        self._cooling = {}     # player idx -> whether their blaster was recharging last frame
        self._ready_at = {}    # player idx -> when their blaster last finished recharging

    def notify(self, message, seconds=2.5):
        """Show a short message at the top of the arena (e.g. after reloading settings)."""
        self._notice, self._notice_until = message, self.t + seconds

    # ---- helpers -------------------------------------------------------
    def font(self, size):
        if size not in self.fonts:
            self.fonts[size] = pygame.font.SysFont("segoeui,arial,helvetica", size, bold=True)
        return self.fonts[size]

    TEXT_CACHE = 600   # rendered strings kept for reuse (the HUD, cards and header repeat every frame)

    def text(self, s, size, color=TEXT, surf=None, **anchor):
        key = (s, size, tuple(color))
        img = self._texts.get(key)
        if img is None:
            if len(self._texts) >= self.TEXT_CACHE:
                del self._texts[next(iter(self._texts))]    # forget the oldest
            img = self._texts[key] = self.font(size).render(s, True, color)
        rect = img.get_rect(**anchor)
        (surf or self.screen).blit(img, rect)
        return rect

    def outlined_text(self, s, size, color, outline=(7, 9, 16), px=2):
        """Text with a dark outline, so it stays readable over beams, glows and bright targets."""
        font = self.font(size)
        fg, bg = font.render(s, True, color), font.render(s, True, outline)
        surf = pygame.Surface((fg.get_width() + 2 * px, fg.get_height() + 2 * px), pygame.SRCALPHA)
        for dx in (-px, 0, px):
            for dy in (-px, 0, px):
                if dx or dy:
                    surf.blit(bg, (px + dx, px + dy))
        surf.blit(fg, (px, px))
        return surf

    def glow(self, color, radius, strength=1.0):
        """A soft round light, brightest in the middle, for add_glow. Cached by colour, size and
        strength (in 8 steps), so drawing one is a single small copy."""
        level = max(1, min(8, round(strength * 8)))
        R = max(2, int(radius))
        key = (tuple(color[:3]), R, level)
        surf = self._glows.get(key)
        if surf is None:
            if len(self._glows) > 300:
                self._glows.clear()
            surf = self._glows[key] = pygame.Surface((2 * R, 2 * R))
            surf.fill((0, 0, 0))                     # black adds nothing
            steps = max(6, R // 2)
            for i in range(steps):                    # outermost (faintest) first
                t = (i + 1) / steps
                c = [int(ch * level / 8 * t * t) for ch in color[:3]]
                pygame.draw.circle(surf, c, (R, R), max(1, int(R * (1 - i / steps))))
        return surf

    def add_glow(self, color, center, radius, strength=1.0):
        """Add light onto the canvas: it brightens what is under it, like a real glow."""
        if strength > 0.06 and radius >= 2:
            surf = self.glow(color, radius, strength)
            self.screen.blit(surf, surf.get_rect(center=(int(center[0]), int(center[1]))),
                             special_flags=pygame.BLEND_RGB_ADD)

    def arc(self, color, center, radius, a0, a1, width):
        """A thick arc from angle a0 to a1 (degrees, clockwise on screen, 0 = right) with round ends."""
        if a1 < a0:
            a0, a1 = a1, a0
        if a1 - a0 < 0.5:
            return
        n = max(2, int((a1 - a0) / 5) + 2)
        cx, cy = center
        pts = [(cx + radius * math.cos(math.radians(a0 + (a1 - a0) * i / (n - 1))),
                cy + radius * math.sin(math.radians(a0 + (a1 - a0) * i / (n - 1)))) for i in range(n)]
        pygame.draw.lines(self.screen, color, False, pts, width)
        for end in (pts[0], pts[-1]):
            pygame.draw.circle(self.screen, color, end, max(1, width // 2))

    def to_screen(self, x, y):
        return (int(C.ARENA_X + x), int(C.ARENA_Y + y))

    # ---- frame ---------------------------------------------------------
    def draw(self, game: Game, dt=0.0, effects=None, mode_index=0, paused=False):
        self.t += dt
        self._dt = dt
        self._effects = effects
        if game.phase == "over" and self._phase != "over":
            self._over_t = 0.0
            self._start_confetti(game)
        elif game.phase == "over":
            self._over_t += dt
        self._phase = game.phase
        self._mode_index = mode_index   # which entry of config.MODES the menu highlights
        # Clear only around the arena: draw_arena covers the arena itself with its grid.
        W, H = self.screen.get_size()
        ax, ay, aw, ah = C.ARENA_X, C.ARENA_Y, C.ARENA_W, C.ARENA_H
        for rect in ((0, 0, W, ay), (0, ay + ah, W, H - ay - ah), (0, ay, ax, ah), (ax + aw, ay, W - ax - aw, ah)):
            if rect[2] > 0 and rect[3] > 0:
                self.screen.fill(BG, rect)
        self.draw_arena(game)
        if game.phase == "ready":
            self.draw_ready(game)
            if self.board and self.board["open"]:
                self.draw_board_screen()
        elif game.phase == "over":
            self.draw_over(game)
        elif paused:
            self.draw_paused()
        # HUD last so the overlay's padding never dims it
        self.draw_header(game)
        self.draw_scores(game)

        offset = effects.shake_offset() if effects else (0, 0)
        if offset != (0, 0):
            self.display.fill(BG)        # a shaken canvas leaves a strip uncovered at one side
        self.display.blit(self.screen, offset)
        if effects:
            effects.draw_flash(self.display)

    def draw_header(self, game):
        self.text("PHOTON RUSH", 18, DIM, midleft=(20, 35))
        # Two short lines, so they never reach the timer in the middle on a narrow window
        self.text("P pause   R restart   Backspace end round", 15, DIM, midright=(C.WINDOW_W - 20, 24))
        self.text("F5 reload   M mute   F11 fullscreen   Esc quit", 15, DIM, midright=(C.WINDOW_W - 20, 46))
        if self.admin:
            self.text("ADMIN", 18, (255, 196, 0), midright=(C.WINDOW_W // 2 - 115, 35))   # left of the timer
        secs = int(math.ceil(game.time_left))
        color = TEXT
        if game.phase == "playing" and game.final_rush and C.ROUND_BANNERS:
            color = lighten(HEAT[1], 0.35)
        if game.phase == "playing" and secs <= 10 and int(self.t * 2) % 2 == 0:
            color = RED
        pill = pygame.Rect(0, 0, 190, 46)
        pill.center = (C.WINDOW_W // 2, 35)
        pygame.draw.rect(self.screen, PANEL, pill, border_radius=23)
        self.text(f"{secs // 60}:{secs % 60:02d}", 34, color, center=(pill.centerx, pill.centery - (2 if C.TIMER_BAR else 0)))
        rush = game.phase == "playing" and game.final_rush and C.ROUND_BANNERS
        if rush:      # the final rush: the pill glows hot
            pygame.draw.rect(self.screen, lerp(PANEL, HEAT[1], 0.5 + 0.5 * math.sin(self.t * 7)), pill, 2,
                             border_radius=23)
        if C.TIMER_BAR and game.phase == "playing" and game.round_seconds > 0:
            left = max(0.0, min(1.0, game.time_left / game.round_seconds))
            bar = pygame.Rect(pill.x + 30, pill.bottom - 8, pill.width - 60, 4)
            pygame.draw.rect(self.screen, lerp(PANEL, DIM, 0.35), bar, border_radius=2)
            fill = RED if secs <= 10 else (HEAT[1] if rush else lerp(DIM, TEXT, 0.5))
            pygame.draw.rect(self.screen, fill, (bar.x, bar.y, max(2, round(bar.width * left)), bar.height),
                             border_radius=2)
        if self.t < self._notice_until:
            box = self.font(18).size(self._notice)
            panel = pygame.Rect(0, 0, box[0] + 32, box[1] + 14)
            panel.midtop = (C.ARENA_X + C.ARENA_W // 2, C.ARENA_Y + 12)
            pygame.draw.rect(self.screen, PANEL, panel, border_radius=10)
            pygame.draw.rect(self.screen, BORDER, panel, 1, border_radius=10)
            self.text(self._notice, 18, TEXT, center=panel.center)

    def draw_arena(self, game):
        ax, ay, aw, ah = C.ARENA_X, C.ARENA_Y, C.ARENA_W, C.ARENA_H
        arena = pygame.Rect(ax, ay, aw, ah)
        if self._grid_key != (aw, ah):              # drawn once, then just copied each frame
            self._grid, self._grid_key = pygame.Surface((aw, ah)), (aw, ah)
            self._grid.fill(ARENA_BG)
            rows = 19                               # square grid cells, however wide the arena is
            cols = max(1, round(aw / (ah / rows)))
            for i in range(1, cols):
                pygame.draw.line(self._grid, GRID, (i * aw // cols, 0), (i * aw // cols, ah))
            for i in range(1, rows):
                pygame.draw.line(self._grid, GRID, (0, i * ah // rows), (aw, i * ah // rows))
        self.screen.blit(self._grid, arena)
        self.draw_arena_border(arena, game.phase == "playing" and game.final_rush and C.ROUND_BANNERS)

        for p in game.players:
            if C.SLIDE:      # no track to draw when blasters stay put
                self.draw_rail(p)
        self.draw_hud(game)                 # behind the targets, so it never hides one
        self.draw_countdown(game)           # (this too)
        for tg in game.targets:
            self.draw_target(tg)
        for pop in game.pops:
            self.draw_pop(pop)
        if C.AIM_GUIDE and game.phase == "playing":
            for p in game.players:
                self.draw_aim_guide(game, p)
        for b in game.beams:
            self.draw_beam(b)
        for p in game.players:
            self.draw_blaster(p, game)
        if game.phase == "playing":
            for p in game.players:
                self.draw_link_warning(p)
        if self._effects:
            self._effects.draw(self)

    BORDER_PAD = 16   # how far the border's glow reaches past the arena's edge
    BORDER_MIDDLE = ((130, 95, 255), (235, 75, 175))   # violet and pink between P1's and P2's colours

    def draw_arena_border(self, arena, hot=False):
        """A neon frame: P1's colour on the left flowing through violet and pink into P2's on the
        right, with a soft glow that slowly breathes and bright corner accents. hot (the final
        rush): a white-hot glow pulses over it."""
        if not C.ARENA_BORDER_GLOW:
            pygame.draw.rect(self.screen, BORDER, arena, 3)
            return
        colors = (C.PLAYERS[0][1], C.PLAYERS[-1][1])
        key = (arena.size, colors)
        if self._border_key != key:
            self._border, self._border_key = self._build_border(arena.size, colors), key
            self._hot_border = self._build_border(arena.size, colors, hot=True)[0]   # now, not mid-round
        glow, line = self._border
        alpha = int(255 * (0.7 + 0.3 * math.sin(self.t * 1.6)))     # the glow slowly breathes
        ox, oy = arena.x - self.BORDER_PAD, arena.y - self.BORDER_PAD
        for (strip, (x, y)), (crisp, _) in zip(glow, line):
            strip.set_alpha(alpha)
            self.screen.blit(strip, (ox + x, oy + y))
            self.screen.blit(crisp, (ox + x, oy + y))
        if hot:
            pulse = int(255 * (0.25 + 0.75 * (0.5 + 0.5 * math.sin(self.t * 7))))
            for strip, (x, y) in self._hot_border:
                strip.set_alpha(pulse)
                self.screen.blit(strip, (ox + x, oy + y))

    def _build_border(self, size, colors, hot=False):
        """The frame's two layers, a wide soft glow and the crisp line with its corners, each cut
        into four strips (top, bottom, left, right) so the empty middle is never drawn. hot: a
        brighter, whiter glow (for the final rush)."""
        w, h = size
        pad = self.BORDER_PAD
        left, right = colors
        glow = pygame.Surface((w + 2 * pad, h + 2 * pad), pygame.SRCALPHA)
        line = glow.copy()
        # The line sits 2 px inside the arena, so it shows in full even at the window's edge.
        x0, y0, x1, y1 = pad + 2, pad + 2, pad + w - 3, pad + h - 3
        stops = (left, *self.BORDER_MIDDLE, right)       # blue -> violet -> pink -> orange

        def at(x):
            """The frame's colour at x: through the stops, so the middle never goes grey."""
            t = min(1.0, max(0.0, (x - x0) / max(1, x1 - x0))) * (len(stops) - 1)
            i = min(int(t), len(stops) - 2)
            return lerp(stops[i], stops[i + 1], t - i)

        def frame(surf, width, alpha, lift=0.0):
            step = 12
            for x in range(x0, x1, step):              # top and bottom: a gradient, piece by piece
                c = (*lighten(at(x + step / 2), lift), alpha)
                for y in (y0, y1):
                    pygame.draw.line(surf, c, (x, y), (min(x + step, x1), y), width)
            for x, c in ((x0, left), (x1, right)):      # the sides: each player's own colour
                pygame.draw.line(surf, (*lighten(c, lift), alpha), (x, y0), (x, y1), width)

        for width, alpha in ((26, 24), (16, 50), (9, 100)):  # widest and faintest first
            frame(glow, width, min(255, alpha * 2) if hot else alpha, 0.55 if hot else 0.0)
        frame(line, 3, 255, 0.15)
        arm = 34                                          # bright L-shaped corner accents
        for cx, cy, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            c = (*lighten(at(cx), 0.55), 255)
            pygame.draw.line(line, c, (cx, cy), (cx + dx * arm, cy), 5)
            pygame.draw.line(line, c, (cx, cy), (cx, cy + dy * arm), 5)
        band, (W, H) = 2 * pad + 4, glow.get_size()      # everything drawn lies within this of the edge
        strips = [pygame.Rect(0, 0, W, band), pygame.Rect(0, H - band, W, band),
                  pygame.Rect(0, band, band, H - 2 * band), pygame.Rect(W - band, band, band, H - 2 * band)]
        cut = lambda surf: [(surf.subsurface(s).copy(), s.topleft) for s in strips]
        return cut(glow), cut(line)

    def draw_hud(self, game):
        """Each player's score, big, in a column above their own blaster (see hud.py). It is
        half see-through between hits, then lights up, grows and counts up when it scores, with
        a "+N" floating beside it. Under it: the streak multiplier and progress to the next one."""
        if not C.HUD_SCORE or game.phase != "playing":
            return
        fx = self._effects
        for p in game.players:
            x, y = self.to_screen(*hud.score_spot(p))
            shown = fx.shown.get(p.idx, p.score) if fx else p.score
            bump = fx.bump.get(p.idx, 0.0) if fx else 0.0
            img = self.font(round(84 * (1 + 0.15 * bump))).render(f"{int(shown):,}", True,
                                                                  lighten(p.color, 0.1 + 0.5 * bump))
            img.set_alpha(int(255 * (C.HUD_SCORE_ALPHA + (1 - C.HUD_SCORE_ALPHA) * bump)))
            rect = img.get_rect(center=(x, y))
            self.screen.blit(img, rect)
            for g in (fx.gains if fx else ()):
                if g.idx == p.idx:
                    t = g.age / g.life
                    gain = self.font(30).render(f"+{g.points:,}", True, lighten(p.color, 0.5))
                    gain.set_alpha(int(255 * (1 - t * t)))
                    self.screen.blit(gain, gain.get_rect(midleft=(rect.right + 12, rect.centery - 8 - 70 * t)))
            if C.STREAK:
                self._draw_hud_streak(p, x, rect.bottom + 6)
            if C.LEAD_CROWN and fx and fx.leader == p.idx:
                pop = fx.lead_pop
                if pop > 0:
                    self.add_glow((255, 196, 0), (x, rect.top - 4), 60, pop)
                self.draw_crown((x, rect.top - 4), 46 * (1 + 0.6 * pop), lerp(ARENA_BG, (255, 196, 0), 0.8 + 0.2 * pop))

    def draw_countdown(self, game):
        """The last COUNTDOWN_SECONDS in big see-through numbers in the middle of the arena, behind
        the targets. Each one punches in as its second starts; the last three are red and bolder."""
        if C.COUNTDOWN_SECONDS <= 0 or game.phase != "playing" or not 0 < game.time_left <= C.COUNTDOWN_SECONDS:
            return
        n = math.ceil(game.time_left)
        into = n - game.time_left                         # 0 as this second starts -> 1 at its end
        final = n <= 3
        size = round((300 if final else 240) * (1 + 0.3 * max(0.0, 1 - into / 0.15)))
        color = RED if final else TEXT
        key = (str(n), size, color)
        img = self._counts.get(key)
        if img is None:
            if len(self._counts) > 120:
                self._counts.clear()
            img = self._counts[key] = self.font(size).render(str(n), True, color)
        img.set_alpha(int(255 * (0.42 if final else 0.22) * (1 - 0.55 * into)))
        self.screen.blit(img, img.get_rect(center=self.to_screen(C.ARENA_W / 2, C.ARENA_H * 0.55)))

    def draw_crown(self, center, width, color):
        """A three-pointed crown (the leader, the winner)."""
        cx, cy = center
        k = width / 2
        shape = ((-1, 0.42), (-1, -0.42), (-0.5, 0.02), (0, -0.62), (0.5, 0.02), (1, -0.42), (1, 0.42))
        pts = [(cx + x * k, cy + y * k) for x, y in shape]
        pygame.draw.polygon(self.screen, color, pts)
        pygame.draw.polygon(self.screen, lighten(color, 0.35), pts, 2)
        for x, y in ((-1, -0.42), (0, -0.62), (1, -0.42)):
            pygame.draw.circle(self.screen, lighten(color, 0.35), (cx + x * k, cy + y * k), max(2, k * 0.12))

    def _start_confetti(self, game):
        """Confetti for the results: the winner's colour (every winner's, in a tie) with gold and white."""
        self._confetti = []
        if not C.CONFETTI or not game.players or max(p.score for p in game.players) <= 0:
            return
        colors = [p.color for p in game.winners()] + [(255, 196, 0), (255, 255, 255)]
        rng = random.Random()
        for _ in range(160):
            self._confetti.append([rng.uniform(0, C.ARENA_W), rng.uniform(-C.ARENA_H * 0.9, -10),
                                   rng.uniform(-60, 60), rng.uniform(60, 200), rng.uniform(0, 360),
                                   rng.uniform(-400, 400), rng.uniform(5, 10), rng.choice(colors)])

    def _draw_confetti(self):
        dt = min(0.05, self._dt)
        live = []
        for c in self._confetti:
            c[3] = min(260.0, c[3] + 220 * dt)                        # falls, up to a drifting speed
            c[0] += (c[2] + 50 * math.sin(self.t * 3 + c[5])) * dt   # sways
            c[1] += c[3] * dt
            c[4] += c[5] * dt
            if c[1] > C.ARENA_H + 20:
                continue
            live.append(c)
            x, y = self.to_screen(c[0], c[1])
            a = math.radians(c[4])
            w, h = c[6], c[6] * 0.45 * (0.3 + 0.7 * abs(math.sin(a * 1.7)))   # flutters as it turns
            ca, sa = math.cos(a), math.sin(a)
            pts = [(x + dx * ca - dy * sa, y + dx * sa + dy * ca) for dx, dy in ((-w, -h), (w, -h), (w, h), (-w, h))]
            pygame.draw.polygon(self.screen, c[7], pts)
        self._confetti = live

    def _counted(self, n, delay=0.0):
        """n counting up from 0 on the results screen (over about a second, easing out)."""
        t = min(1.0, max(0.0, (self._over_t - delay) / 1.1))
        return int(round(n * (1 - (1 - t) ** 3)))

    def _draw_hud_streak(self, p, x, top):
        """The multiplier ("x3") and one pip per hit toward the next one (all lit at the max)."""
        step, maxed = max(1, C.STREAK_STEP), p.multiplier >= C.STREAK_MAX
        lit = step if maxed else p.streak % step
        y = top + 12
        pips_w = step * 22 - 6
        width = pips_w + (58 if p.multiplier > 1 else 0)
        x0 = x - width // 2
        if p.multiplier > 1:
            pill = pygame.Rect(x0, y - 12, 48, 24)
            pygame.draw.rect(self.screen, lerp(ARENA_BG, p.color, 0.85), pill, border_radius=12)
            self.text(f"x{p.multiplier}", 18, BG, center=pill.center)
            x0 = pill.right + 10
        for i in range(step):
            c = (x0 + i * 22 + 8, y)
            if i < lit:
                pygame.draw.circle(self.screen, lerp(ARENA_BG, lighten(p.color, 0.3 if maxed else 0.0), 0.9), c, 8)
            else:
                pygame.draw.circle(self.screen, lerp(ARENA_BG, p.color, 0.35), c, 8, 2)

    def draw_rail(self, p: Player):
        (x0, y0), (x1, y1) = (self.to_screen(*self._edge_pt(p, s)) for s in (0.0, 1.0))
        color = lerp(BG, p.color, 0.4)
        pygame.draw.line(self.screen, color, (x0, y0), (x1, y1), 8)
        for end in ((x0, y0), (x1, y1)):
            pygame.draw.circle(self.screen, color, end, 7)

    @staticmethod
    def _edge_pt(p, slide):
        from .model import edge_position
        return edge_position(p.edge, slide)

    def draw_aim_guide(self, game, p: Player):
        """Dashed trajectory line from the muzzle to where the laser would stop, following any
        ricochets, so players can line up bank shots."""
        path, will_hit = game.aim_path(p)
        x1, y1 = path[-1]
        muzzle = C.BODY_RADIUS + 18            # start at the barrel tip, not inside the body
        period = C.AIM_DASH + C.AIM_GAP
        color = lerp(BG, p.beam_color, 0.7)
        first = muzzle + (self.t * C.AIM_GUIDE_SPEED) % period - period   # marching dashes
        done = 0.0                             # distance along the path where this leg starts
        for (ax, ay), (bx, by) in zip(path, path[1:]):
            length = math.hypot(bx - ax, by - ay)
            if length == 0:
                continue
            ux, uy = (bx - ax) / length, (by - ay) / length
            s = first + math.floor((done - first) / period) * period     # first dash reaching this leg
            while s < done + length:
                a, b = max(s, done, muzzle), min(s + C.AIM_DASH, done + length)
                if b > a:
                    pygame.draw.line(self.screen, color,
                                     self.to_screen(ax + ux * (a - done), ay + uy * (a - done)),
                                     self.to_screen(ax + ux * (b - done), ay + uy * (b - done)), 3)
                s += period
            done += length
        if done <= muzzle:
            return
        if p.pierce:
            # A piercing shot runs to the wall: ring every target it would pop instead.
            for tg in game.aim_hits(p):
                pygame.draw.circle(self.screen, TEXT, self.to_screen(tg.x, tg.y), int(tg.radius) + 5, 2)
            pygame.draw.circle(self.screen, color, self.to_screen(x1, y1), max(5, round(p.beam_width / 2)), 2)
        else:
            # Ring where the beam would end, as wide as this player's laser; white when it would hit.
            ring = max(8 if will_hit else 5, round(p.beam_width / 2))
            pygame.draw.circle(self.screen, TEXT if will_hit else color, self.to_screen(x1, y1), ring, 2)

    def draw_target(self, tg):
        """A target (or power-up) with a soft glow, a ripple when it appears and a thin ring that
        runs down with its time left, brightening near the end; it blinks out in its last second."""
        remaining = tg.life - tg.age
        if remaining < 1.0 and int(remaining * 8) % 2 == 0:
            return  # blink out before vanishing
        r = tg.radius * min(1.0, tg.age / 0.25)  # grow in when it appears
        if r < 2:
            return
        c = self.to_screen(tg.x, tg.y)
        if C.TARGET_GLOW:
            self.add_glow(tg.color, c, r * 2.1, 0.45)
        if C.TARGET_RIPPLE and tg.age < 0.5:
            e = tg.age / 0.5
            pygame.draw.circle(self.screen, lerp(ARENA_BG, lighten(tg.color, 0.4), 1 - e), c,
                               int(tg.radius * (1.1 + 1.6 * e)), 2)
        if tg.ability:
            self.draw_ability_target(tg, r)
        else:
            draw_bullseye(self.screen, tg.color, c, r)
        if C.TARGET_TIMERS and tg.life > 0:
            left = max(0.0, remaining / tg.life)
            self.arc(lerp(ARENA_BG, TEXT, 0.28 + 0.5 * (1 - left)), c, r + 6, -90, -90 + 360 * left, 2)

    def draw_ability_target(self, tg, r):
        """A power-up: a hexagon with its ability's icon, drawn with a glitch look. Just after a
        teleport it leaves a fading ghost behind and splits into red / cyan copies for a moment."""
        cx, cy = self.to_screen(tg.x, tg.y)
        hexagon = lambda x, y, rr: [(x + rr * math.cos(math.pi / 3 * k + math.pi / 6),
                                     y + rr * math.sin(math.pi / 3 * k + math.pi / 6)) for k in range(6)]
        if tg.ghost is not None and tg.ghost_age < 0.25:      # where it just jumped from
            gx, gy = self.to_screen(*tg.ghost)
            pygame.draw.polygon(self.screen, lerp(BG, tg.color, 0.6 * (1 - tg.ghost_age / 0.25)),
                                hexagon(gx, gy, r), 2)
        glitchy = tg.glitch_distance > 0               # a power-up that does not glitch looks steady
        fresh = tg.ghost is not None and tg.ghost_age < 0.12
        split = 6 if fresh else (2 if glitchy and random.random() < 0.15 else 0)   # colour split: strong after a jump
        if split:
            for dx, c in ((-split, (255, 60, 90)), (split, (60, 230, 255))):
                pygame.draw.polygon(self.screen, lerp(BG, c, 0.55), hexagon(cx + dx, cy, r), 3)
        pygame.draw.polygon(self.screen, lerp(BG, tg.color, 0.35), hexagon(cx, cy, r))
        pygame.draw.polygon(self.screen, lighten(tg.color, 0.3), hexagon(cx, cy, r), 3)
        self.draw_ability_icon(tg.ability, (cx, cy), r * 0.55, TEXT)
        if fresh or (glitchy and random.random() < 0.06):      # a torn scanline through it
            band = pygame.Rect(cx - r, cy + random.randint(-int(r // 2), int(r // 2)), 2 * r, 4)
            pygame.draw.rect(self.screen, lighten(tg.color, 0.5), band.move(random.choice((-8, 8)), 0))

    def draw_ability_icon(self, ability, center, s, color):
        """grow: an upright laser beam with arrows pushing out on both sides (the beam gets wider);
        ricochet: a line bouncing off a wall."""
        x, y = center
        if ability == "grow":
            beam = pygame.Rect(0, 0, max(3, round(s * 0.45)), round(s * 2))
            beam.center = (round(x), round(y))
            pygame.draw.rect(self.screen, color, beam, border_radius=max(1, beam.width // 3))
            for d in (-1, 1):             # arrowheads pointing away from the beam
                tip, base = x + d * s * 1.15, x + d * s * 0.5
                pygame.draw.polygon(self.screen, color, [(tip, y), (base, y - s * 0.45), (base, y + s * 0.45)])
        elif ability == "ricochet":
            pts = [(x - s, y + s * 0.7), (x, y - s * 0.6), (x + s, y + s * 0.7)]
            pygame.draw.lines(self.screen, color, False, pts, max(2, round(s / 4)))
            pygame.draw.line(self.screen, color, (x - s * 0.6, y - s * 0.9), (x + s * 0.6, y - s * 0.9), 2)
        else:
            self.text("?", int(s * 2), color, center=center)

    def draw_pop(self, pop):
        """A hit target zapped out of existence over POP_SECONDS: a white-hot flash and a burst,
        electric arcs crackling off it, glitching that gets worse (colour split, torn slices,
        flicker), then it collapses into a line and a dot like an old screen switching off."""
        total = max(1e-6, C.POP_SECONDS)
        prog = min(1.0, pop.age / total)
        c = self.to_screen(pop.x, pop.y)
        k = pop.radius / 24              # everything scales with the target's size

        burst = min(1.0, pop.age / min(0.35, total))       # the burst ring and rays
        if burst < 1:
            color = lerp(lighten(pop.color, 0.4), BG, burst)
            pygame.draw.circle(self.screen, color, c, int(pop.radius * (0.8 + 1.6 * burst)), 3)
            for i in range(8):
                a = i * math.pi / 4 + 0.4
                r0, r1 = k * (14 + 36 * burst), k * (24 + 44 * burst)
                pygame.draw.line(self.screen, color,
                                 (c[0] + math.cos(a) * r0, c[1] + math.sin(a) * r0),
                                 (c[0] + math.cos(a) * r1, c[1] + math.sin(a) * r1), 3)

        collapse = 0.75                                    # the last quarter is the switch-off
        if prog < collapse:
            g = prog / collapse                            # glitch strength, 0 -> 1
            if random.random() > 0.1 + 0.45 * g:           # flickers more and more
                self._draw_glitched_target(pop, c, g)
            if random.random() < 0.75:                     # crackling arcs, fewer as it dies
                for _ in range(random.randint(1, 3)):
                    self._draw_arc(c, pop.radius, lighten(pop.color, 0.7))
        else:
            self._draw_switch_off(pop, c, (prog - collapse) / (1 - collapse))

    def _draw_glitched_target(self, pop, c, g):
        """The target, white-hot at first, split into red / cyan copies and torn into slices."""
        r = pop.radius
        flash = max(0.0, 1 - pop.age / 0.12)
        body = lerp(pop.color, (255, 255, 255), 0.25 + 0.75 * flash)
        size = int(2 * r + 6)
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        h = size / 2
        if pop.ability:                                    # a power-up keeps its hexagon and icon
            hexagon = [(h + r * math.cos(math.pi / 3 * i + math.pi / 6),
                        h + r * math.sin(math.pi / 3 * i + math.pi / 6)) for i in range(6)]
            pygame.draw.polygon(surf, lerp(BG, body, 0.5), hexagon)
            pygame.draw.polygon(surf, body, hexagon, 3)
            screen, self.screen = self.screen, surf
            self.draw_ability_icon(pop.ability, (h, h), r * 0.55, TEXT)
            self.screen = screen
        else:
            draw_bullseye(surf, body, (h, h), r)
        x0, y0 = c[0] - h, c[1] - h

        split = int((2 + 9 * g) * max(0.6, r / 24))
        for dx, tint in ((-split, (255, 60, 90, 150)), (split, (60, 230, 255, 150))):
            ghost = surf.copy()
            ghost.fill(tint, special_flags=pygame.BLEND_RGBA_MULT)
            self.screen.blit(ghost, (x0 + dx, y0 + random.randint(-1, 1)))

        strip = max(3, int(r / 4))                          # torn horizontal slices
        for y in range(0, size, strip):
            dx = random.uniform(-1, 1) * r * 0.6 * g if random.random() < 0.25 + 0.5 * g else 0
            self.screen.blit(surf, (x0 + dx, y0 + y), pygame.Rect(0, y, size, strip))

    def _draw_arc(self, c, r, color):
        """A jagged spark of electricity leaping off the target."""
        a = random.uniform(0, 2 * math.pi)
        length = r * random.uniform(1.1, 2.0)
        ux, uy = math.cos(a), math.sin(a)
        pts = []
        for i in range(6):
            d = r * 0.4 + length * i / 5
            jag = random.uniform(-1, 1) * r * 0.25 if 0 < i < 5 else 0
            pts.append((c[0] + ux * d - uy * jag, c[1] + uy * d + ux * jag))
        pygame.draw.lines(self.screen, color, False, pts, 2)

    def _draw_switch_off(self, pop, c, s):
        """Squash into a bright horizontal line, then shrink to a dot and vanish."""
        r = pop.radius
        glow = lerp(lighten(pop.color, 0.6), (255, 255, 255), s)
        if s < 0.6:
            t = s / 0.6
            w, hgt = 2 * r * (1 + 0.5 * t), max(2, 2 * r * (1 - t) ** 2)
            rect = pygame.Rect(0, 0, int(w), int(hgt))
            rect.center = c
            pygame.draw.rect(self.screen, glow, rect)
        else:
            t = (s - 0.6) / 0.4
            w = 3 * r * (1 - t)
            if w >= 2:
                pygame.draw.line(self.screen, glow, (c[0] - w / 2, c[1]), (c[0] + w / 2, c[1]), 2)
            pygame.draw.circle(self.screen, (255, 255, 255), c, max(1, int(4 * max(0.6, r / 24) * (1 - t))))

    @staticmethod
    def shot_color(b):
        """This shot's colour: a bright shade of the laser's colour. The hue swings a little
        (warmer / cooler) and the saturation from pastel to vivid (LASER_TINT), but brightness
        always stays high. Each shot gets its own shade, fixed for as long as it shows."""
        k = max(0.0, C.LASER_TINT)
        if k == 0:
            return b.color
        rng = random.Random(b.shooter * 1_000_003 + b.shot)
        c = pygame.Color(*b.color)
        h, s, v, a = c.hsva
        c.hsva = ((h + rng.uniform(-11, 11) * k) % 360,                          # warmer or cooler
                  min(100.0, max(25.0, s * (1 - rng.uniform(-0.05, 0.5) * k))),  # vivid to pastel
                  min(100.0, max(90.0, v + rng.uniform(-3, 6))), a)              # always bright
        return (c.r, c.g, c.b)

    def draw_beam(self, b):
        """A shot: the beam shoots out from the muzzle (BEAM_GROW_SECONDS), then flickers as it
        fades. Only the drawing is animated: the hit was already decided when the shot fired."""
        if C.BEAM_SECONDS <= 0:
            return
        color = self.shot_color(b)
        grow_time = max(1e-6, min(C.BEAM_GROW_SECONDS, C.BEAM_SECONDS * 0.9))
        grow = min(1.0, b.age / grow_time)                          # 0 -> 1 while extending
        f = 1.0 - max(0.0, b.age - grow_time) / (C.BEAM_SECONDS - grow_time)   # 1 -> 0 while fading
        if f <= 0:
            return
        points = [self.to_screen(x, y) for x, y in (b.path or ((b.x0, b.y0), (b.x1, b.y1)))]
        legs = [math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(points, points[1:])]
        reached = grow * sum(legs)                   # how far along the path the beam has got

        # Shimmer: width and brightness jitter a little every frame, like live energy.
        s = C.BEAM_SHIMMER
        jitter = 1.0 + random.uniform(-s, s)
        glow_f = min(1.0, f * (1.0 + random.uniform(-s, s) * 0.6))
        # A landed beam fades by narrowing to a thread while it stays bright (darkening it turned
        # wide beams into dull brown planks). While it is fully lit it is exactly as wide as its
        # hitbox, so what you see is still what it hit.
        narrow = f ** 0.6
        full = max(1.0, b.width)
        w = max(1, round(full * narrow))
        core_w = max(1, round(full / 3 * narrow * (1.0 + random.uniform(-s, s))))
        # The glow around it, outermost first: (brightness, x the beam's width, + px). A wide beam
        # gets a three-step soft edge, so it reads as light rather than a flat band.
        halos = ((0.08, 1.55, 16), (0.16, 1.32, 10), (0.28, 1.12, 5)) if full >= 14 else ((0.26, 1.0, 9),)
        layers = [(lerp(ARENA_BG, color, t + 0.14 * glow_f), max(1, round((full * m + add) * narrow * jitter)))
                  for t, m, add in halos]
        beam_c = lerp(ARENA_BG, color, 0.6 + 0.4 * f)
        layers += [(beam_c, w), (lerp(lighten(color, 0.55), (255, 255, 255), glow_f), core_w)]
        done, head = 0.0, points[0]
        for (p, q), length in zip(zip(points, points[1:]), legs):
            if done >= reached or length == 0:
                break
            k = min(1.0, (reached - done) / length)
            head = (p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k)
            for layer_c, width in layers:
                pygame.draw.line(self.screen, layer_c, p, head, width)
            if done > 0:                              # round off the corner at a bounce
                pygame.draw.circle(self.screen, beam_c, p, max(1, w // 2))
            done += length

        if grow < 1.0:   # bright tip while the beam is still travelling out
            pygame.draw.circle(self.screen, (255, 255, 255), (int(head[0]), int(head[1])), max(3, w // 2 + 2))
            return
        settle = 1 - f   # 0 when the beam has just landed, 1 when it is gone
        for prev, corner in zip(points, points[1:-1]):   # sparks where it bounced off a wall
            self.draw_wall_sparks(b, color, corner, (corner[0] - prev[0], corner[1] - prev[1]), settle, f)
        (xp, yp), (x1, y1) = points[-2], points[-1]
        if b.hit and not b.pierce:   # a piercing beam ends at the wall; its pops mark the hits
            pygame.draw.circle(self.screen, lerp(BG, lighten(color), f), (x1, y1),
                               int(w / 2 + 14 + 22 * settle), 3)
        else:
            self.draw_wall_sparks(b, color, (x1, y1), (x1 - xp, y1 - yp), settle, f)

    def draw_wall_sparks(self, b, color, end, direction, settle, f):
        """Short sparks bouncing back off the wall where a beam ended or bounced. The angles are
        fixed per spot (seeded by where it is) so they do not jump around between frames."""
        dx, dy = direction
        length = math.hypot(dx, dy)
        if length == 0:
            return
        back = math.atan2(-dy, -dx)                   # pointing back toward the shooter
        rng = random.Random(hash((round(end[0]), round(end[1]), b.shooter)))
        # Wider lasers make a bigger burst (6 px is the normal size).
        size = C.WALL_SPARK_SIZE * (max(1.0, b.width) / 6.0) ** C.WALL_SPARK_GROWTH
        ex, ey = int(end[0]), int(end[1])
        # Keep the burst inside the arena: it must not spill into the header or score strip.
        old_clip = self.screen.get_clip()
        self.screen.set_clip(pygame.Rect(C.ARENA_X, C.ARENA_Y, C.ARENA_W, C.ARENA_H))
        # Impact flash: a soft glow and a white-hot dot at the wall, gone in the first third.
        flash = 1.0 - min(1.0, settle * 3.0)
        if flash > 0:
            pygame.draw.circle(self.screen, lerp(BG, color, 0.3 * flash), (ex, ey), int(18 * size))
            pygame.draw.circle(self.screen, lerp(BG, lighten(color, 0.5), 0.6 * flash), (ex, ey), int(10 * size))
            pygame.draw.circle(self.screen, lerp(BG, (255, 255, 255), flash), (ex, ey), max(2, int(5 * size)))
        # Sparks flying back off the wall: they shoot out fast, then slow down and fade.
        spread = 1.0 - (1.0 - settle) ** 2               # ease-out
        glow = lerp(BG, color, 0.5 * f)
        core = lerp(BG, lighten(color, 0.6), f)
        for _ in range(C.WALL_SPARKS):
            a = back + rng.uniform(-1.35, 1.35)
            reach = rng.uniform(26, 60) * size
            edge = b.width / 2                       # start at the beam's edge, not hidden under it
            r0, r1 = edge + reach * 0.75 * spread, edge + reach * (0.45 + 0.75 * spread)
            p_from = (end[0] + math.cos(a) * r0, end[1] + math.sin(a) * r0)
            p_to = (end[0] + math.cos(a) * r1, end[1] + math.sin(a) * r1)
            pygame.draw.line(self.screen, glow, p_from, p_to, max(2, round(5 * size)))
            pygame.draw.line(self.screen, core, p_from, p_to, max(1, round(2 * size)))
        self.screen.set_clip(old_clip)

    def draw_blaster(self, p: Player, game=None):
        """A blaster: its body and barrel, plus (during a round) a kick and a muzzle flash when it
        fires, its charge and power-up arcs, and a glow that gets hotter with its streak."""
        x, y = self.to_screen(*p.pos)
        r = C.BODY_RADIUS
        dx, dy = p.direction
        playing = game is not None and game.phase == "playing"
        cd = max(1e-6, C.FIRE_COOLDOWN)
        cool = min(1.0, max(0.0, p.cooldown / cd))   # 1 the moment it fires, 0 when ready again
        if playing:
            kick = C.BLASTER_RECOIL * max(0.0, (cool - 0.6) / 0.4) ** 2
            x, y = round(x - dx * kick), round(y - dy * kick)
            if C.BLASTER_HEAT and p.multiplier > 1:
                self._draw_heat(p, (x, y))
            if C.BLASTER_GAUGES:
                self._draw_gauges(p, game, (x, y), cool)
        start = (x + dx * r * 0.3, y + dy * r * 0.3)
        end = (x + dx * (r + 18), y + dy * (r + 18))
        pygame.draw.line(self.screen, lighten(p.color, 0.6), start, end, 9)
        draw_shape(self.screen, p.shape, p.color, (x, y), r, facing=p.heading)
        self.text(p.name, 16, (10, 14, 24), center=(x, y))
        flash = (p.cooldown - (C.FIRE_COOLDOWN - 0.08)) / 0.08     # 1 -> 0 over 0.08 s after a shot
        if flash > 0:
            self.add_glow(lighten(p.beam_color, 0.3), end, 34, flash)
            pygame.draw.circle(self.screen, (255, 255, 255), (int(end[0]), int(end[1])), max(3, int(9 * flash)))

    LINK_COLORS = {"ok": (80, 210, 120), "waiting": (255, 196, 0), "lost": RED}

    def link_state(self, p):
        """(state, words) of player p's blaster link, or None when p uses the keyboard."""
        return self.inputs[p.idx] if self.inputs and p.idx < len(self.inputs) else None

    def draw_link_warning(self, p):
        """Over a blaster whose link is down: a blinking "BLASTER: reconnecting" (or "no signal",
        ...), so nobody wonders why it stopped responding."""
        st = self.link_state(p)
        if not st or st[0] == "ok":
            return
        x, y = self.to_screen(*p.pos)
        words = f"BLASTER: {st[1]}"
        w, h = self.font(20).size(words)
        pill = pygame.Rect(0, 0, w + 34, h + 12)
        pill.midbottom = (min(C.WINDOW_W - pill.width // 2 - 8, max(pill.width // 2 + 8, x)), y - 72)
        color = self.LINK_COLORS.get(st[0], RED)
        on = int(self.t * 3) % 2 == 0
        pygame.draw.rect(self.screen, PANEL, pill, border_radius=pill.height // 2)
        pygame.draw.rect(self.screen, color if on else lerp(PANEL, color, 0.4), pill, 2, border_radius=pill.height // 2)
        pygame.draw.circle(self.screen, color, (pill.x + 16, pill.centery), 5)
        self.text(words, 20, TEXT, midleft=(pill.x + 26, pill.centery))

    def _draw_gauges(self, p, game, center, cool):
        """Arcs over the blaster, facing into the arena. The inner one is the charge: full when it
        can fire, empty right after a shot, refilling over FIRE_COOLDOWN (with a glint when it is
        ready again). Further out, one arc per active power-up in its colour, draining as its time
        runs out and blinking for the last 2 seconds (the same colour as its target and popup)."""
        a0 = INWARD[p.edge] - 90                       # left end of the half circle, seen from the blaster
        rad = C.BODY_RADIUS + 14
        if cool <= 0 and self._cooling.get(p.idx):
            self._ready_at[p.idx] = self.t
        self._cooling[p.idx] = cool > 0
        glint = max(0.0, 1 - (self.t - self._ready_at.get(p.idx, -9.0)) / 0.2)
        self.arc(lerp(ARENA_BG, p.color, 0.25), center, rad, a0, a0 + 180, 4)
        if cool > 0:      # recharging: a dimmer arc growing back
            self.arc(lerp(ARENA_BG, p.color, 0.7), center, rad, a0, a0 + 180 * (1 - cool), 4)
        else:
            self.arc(lerp(lighten(p.color, 0.3), (255, 255, 255), glint), center, rad, a0, a0 + 180, 4)
        for k, name in enumerate(sorted(n for n, left in p.abilities.items() if left > 0)):
            left = p.abilities[name]
            kind = game.ability_types.get(name, {})
            total = max(left, kind.get("duration", left))
            color = kind.get("color", TEXT)
            if left < 2.0 and int(self.t * 8) % 2 == 0:
                color = lerp(color, ARENA_BG, 0.65)     # about to run out
            rr = rad + 10 * (k + 1)
            self.arc(lerp(ARENA_BG, color, 0.22), center, rr, a0, a0 + 180, 3)
            self.arc(color, center, rr, a0, a0 + 180 * left / total, 4)

    def _draw_heat(self, p, center):
        """A glow under the blaster that gets bigger, brighter and hotter (red to yellow-white) with
        each streak multiplier, flickering like a flame."""
        heat = (p.multiplier - 1) / max(1, C.STREAK_MAX - 1)              # 0 .. 1
        t = heat * (len(HEAT) - 1)
        i = min(int(t), len(HEAT) - 2)
        color = lerp(HEAT[i], HEAT[i + 1], t - i)
        flicker = 0.8 + 0.2 * math.sin(self.t * 19 + p.idx * 2) * math.sin(self.t * 7.7)
        self.add_glow(color, center, C.BODY_RADIUS * (2.2 + 1.2 * heat), (0.45 + 0.45 * heat) * flicker)

    def draw_scores(self, game):
        n = len(game.players)
        w, h, gap = 360, 56, 18
        y = C.ARENA_Y + C.ARENA_H + 28         # below the blasters, which stick out under the arena
        lead = max(p.score for p in game.players)
        for p in game.players:
            # centred under the player's own blaster (kept inside the window)
            cx = min(C.WINDOW_W - gap - w // 2, max(gap + w // 2, self.to_screen(*p.pos)[0]))
            card = pygame.Rect(cx - w // 2, y, w, h)
            pygame.draw.rect(self.screen, PANEL, card, border_radius=12)
            if n > 1 and lead > 0 and p.score == lead:
                pygame.draw.rect(self.screen, p.color, card, 3, border_radius=12)
            draw_shape(self.screen, p.shape, p.color, (card.x + 30, card.centery), 13)
            name = self.text(p.name, 22, TEXT, midleft=(card.x + 56, card.centery - 9))
            if game.phase == "playing" and p.multiplier > 1:   # streak badge next to the name, e.g. "x3"
                badge = pygame.Rect(0, 0, 44, 22)
                badge.midleft = (name.right + 10, name.centery)
                pygame.draw.rect(self.screen, p.color, badge, border_radius=11)
                self.text(f"x{p.multiplier}", 17, BG, center=badge.center)
            active = p.abilities if game.phase == "playing" else {}
            pierce = "  pierce" if p.pierce and not active else ""   # make room for ability tags
            bounce = f"  {p.bounces} bounce{'' if p.bounces == 1 else 's'}" if p.bounces else ""
            info = self.text(f"laser {p.beam_width:g}px{bounce}{pierce}", 15, DIM,
                             midleft=(card.x + 56, card.centery + 13))
            x = info.right + 8
            for ability, left in active.items():   # each active ability: its icon and seconds left
                color = game.ability_types.get(ability, {}).get("color", TEXT)
                tag = pygame.Rect(x, info.centery - 9, 46, 18)
                pygame.draw.rect(self.screen, lerp(PANEL, color, 0.35), tag, border_radius=9)
                self.draw_ability_icon(ability, (tag.x + 11, tag.centery), 5, lighten(color, 0.5))
                self.text(f"{math.ceil(left)}s", 14, TEXT, midleft=(tag.x + 21, tag.centery))
                x = tag.right + 5
            self.text(f"{p.score:,}", 34, p.color, midright=(card.right - 18, card.centery))
            st = self.link_state(p)
            if st:       # the blaster's link: green connected, yellow waiting, red lost (blinking)
                color = self.LINK_COLORS.get(st[0], RED)
                if st[0] == "ok" or int(self.t * 3) % 2 == 0:
                    pygame.draw.circle(self.screen, color, (card.right - 10, card.top + 10), 4)

    # ---- overlays ------------------------------------------------------
    def _dim_arena(self):
        self.overlay.fill((8, 11, 20, 215))
        self.screen.blit(self.overlay, (C.ARENA_X - self.OVERLAY_PAD, C.ARENA_Y - self.OVERLAY_PAD))

    def wrap(self, s, size, width):
        """Split s into lines that fit width pixels at this font size."""
        lines, line = [], ""
        for word in s.split():
            trial = f"{line} {word}".strip()
            if line and self.font(size).size(trial)[0] > width:
                lines.append(line)
                line = word
            else:
                line = trial
        return lines + [line] if line else lines

    def draw_ready(self, game):
        """The start menu: title, one card per game mode, and the ENTER box."""
        self._dim_arena()
        cx, top = C.ARENA_X + C.ARENA_W // 2, C.ARENA_Y
        colors = [p[1] for p in C.PLAYERS]

        # Title: the course above, big name and a laser line underneath
        if C.CREDIT_COURSE:
            self.text(C.CREDIT_COURSE.upper(), 22, DIM, center=(cx, top + 62))
        title = self.text("PHOTON RUSH", 92, TEXT, center=(cx, top + 122))
        self.draw_title_laser(title.left + 10, title.right - 10, top + 180, colors)
        if C.CREDIT_LINE:
            self.text(C.CREDIT_LINE, 17, DIM, center=(cx, top + 203))

        # Menu cards: one per game mode. The chosen card is lit up in an accent colour and lifted slightly.
        cards = list(C.MODES)
        n = len(cards)
        w, h, gap = 320, 200, 32
        x = cx - (n * w + (n - 1) * gap) // 2
        for i, (name, players, blurb) in enumerate(cards):
            chosen = i == self._mode_index
            card = pygame.Rect(x, top + 228 - (6 if chosen else 0), w, h)
            # Solo: P1's colour, Double: P2's
            accent = colors[min(players, len(colors)) - 1]
            if chosen:   # soft glow behind the chosen card
                glow = card.inflate(16, 16)
                pygame.draw.rect(self.screen, lerp(BG, accent, 0.35), glow, border_radius=24)
            pygame.draw.rect(self.screen, (32, 41, 64) if chosen else PANEL, card, border_radius=18)
            pygame.draw.rect(self.screen, lighten(accent, 0.2) if chosen else BORDER, card,
                             3 if chosen else 1, border_radius=18)
            # one blaster icon per player, in each player's colour and shape
            icons = C.PLAYERS[:players]
            span = 56
            ix = card.centerx - (len(icons) - 1) * span // 2
            for _pname, color, shape, _edge in icons:
                c = color if chosen else lerp(color, PANEL, 0.45)
                pygame.draw.line(self.screen, lighten(c, 0.6), (ix, card.top + 58), (ix, card.top + 30), 7)
                draw_shape(self.screen, shape, c, (ix, card.top + 62), 18, facing=-90)
                ix += span
            self.text(name.upper(), 38, TEXT if chosen else DIM, center=(card.centerx, card.top + 116))
            for k, line in enumerate(self.wrap(blurb, 18, w - 48)):
                self.text(line, 18, DIM if chosen else lerp(DIM, PANEL, 0.4),
                          center=(card.centerx, card.top + 154 + k * 24))
            x += w + gap
        if n > 1:   # arrows either side of the cards
            pulse = 0.5 + 0.5 * math.sin(self.t * 4)
            arrow = lerp(DIM, TEXT, pulse)
            half = (n * w + (n - 1) * gap) // 2 + 34
            for side in (-1, 1):
                ax, ay = cx + side * half, top + 322
                pygame.draw.polygon(self.screen, arrow,
                                    [(ax + side * 12, ay), (ax - side * 6, ay - 16), (ax - side * 6, ay + 16)])

        # Controls for the chosen mode, one line
        hints = "      ".join(f"{p.name}  {KEYMAPS[p.idx].describe(C.SLIDE)}" for p in game.players)
        self.text(hints, 18, DIM, center=(cx, top + 462))
        links = [(p, self.link_state(p)) for p in game.players if self.link_state(p)]
        if links:    # physical blasters: is each one connected yet?
            parts = [(p, st, f"{p.name} blaster: {st[1]}") for p, st in links]
            gap = 40
            total = sum(self.font(18).size(s)[0] + 18 for *_, s in parts) + gap * (len(parts) - 1)
            x = cx - total // 2
            for p, st, s in parts:
                color = self.LINK_COLORS.get(st[0], RED)
                pygame.draw.circle(self.screen, color, (x + 6, top + 492), 5)
                rect = self.text(s, 18, TEXT if st[0] == "ok" else color, midleft=(x + 18, top + 492))
                x = rect.right + gap

        # The ENTER box: a steady box whose border breathes, so it reads as "the next step"
        box = pygame.Rect(0, 0, 440, 72)
        box.center = (cx, top + 560)
        pulse = 0.5 + 0.5 * math.sin(self.t * 3)
        pygame.draw.rect(self.screen, (32, 41, 64), box, border_radius=36)
        pygame.draw.rect(self.screen, lerp(BORDER, TEXT, pulse), box, 3, border_radius=36)
        self.text("Press ENTER to play", 32, TEXT, center=box.center)
        hint = "Left / Right to choose a mode" + ("      L  leaderboard" if self.board else "")
        self.text(hint, 16, DIM, center=(cx, box.bottom + 22))

        self.draw_target_legend(game, cx, top + 668)

    def draw_title_laser(self, x0, x1, y, colors):
        """A thin beam under the title, fading between the player colours, with a bright spark
        that sweeps along it."""
        steps = 48
        for i in range(steps):
            t = i / (steps - 1)
            c = lerp(colors[0], colors[-1], t)
            xa, xb = x0 + (x1 - x0) * i / steps, x0 + (x1 - x0) * (i + 1) / steps
            pygame.draw.line(self.screen, lerp(BG, c, 0.35), (xa, y), (xb, y), 9)   # glow
            pygame.draw.line(self.screen, c, (xa, y), (xb, y), 3)
        s = (self.t * 0.45) % 1.0
        sx = x0 + (x1 - x0) * s
        pygame.draw.circle(self.screen, lighten(lerp(colors[0], colors[-1], s), 0.7), (int(sx), y), 5)

    def draw_target_legend(self, game, cx, y):
        """One bullseye per target type that can appear, at its relative size, with its points."""
        types = [t for t in game.target_types.values() if t["weight"] > 0]
        if not types:
            return
        w = 200
        x = cx - len(types) * w // 2
        for t in types:
            draw_bullseye(self.screen, t["color"], (x + 30, y), max(6, min(24, t["radius"] * 0.6)))
            self.text(points_label(t["points"]), 20, TEXT, midleft=(x + 66, y))
            x += w

    def draw_paused(self):
        """The frozen round shows through a lighter dim, so players can see where they were."""
        self.overlay.fill((8, 11, 20, 150))
        self.screen.blit(self.overlay, (C.ARENA_X - self.OVERLAY_PAD, C.ARENA_Y - self.OVERLAY_PAD))
        cx, cy = C.ARENA_X + C.ARENA_W // 2, C.ARENA_Y + C.ARENA_H // 2
        box = pygame.Rect(0, 0, 420, 170)
        box.center = (cx, cy)
        pygame.draw.rect(self.screen, PANEL, box, border_radius=22)
        pygame.draw.rect(self.screen, BORDER, box, 2, border_radius=22)
        # Pause symbol (two bars) and the word, centred together.
        word_w = self.font(56).size("PAUSED")[0]
        left = cx - (44 + 18 + word_w) // 2
        for x in (left, left + 28):
            pygame.draw.rect(self.screen, TEXT, (x, cy - 50, 16, 46), border_radius=4)
        self.text("PAUSED", 56, TEXT, midleft=(left + 44 + 18, cy - 27))
        self.text("Press P to resume", 24, DIM, center=(cx, cy + 40))

    # ---- leaderboard -----------------------------------------------------
    def draw_leaderboard(self, rect, mode, entries, new_ids=(), rows=None):
        """A panel listing the top scores: rank, name, points, targets and accuracy.
        Entries in new_ids (just saved) are highlighted when they are in the list shown."""
        rows = rows or C.LEADERBOARD_SIZE
        pygame.draw.rect(self.screen, PANEL, rect, border_radius=18)
        pygame.draw.rect(self.screen, BORDER, rect, 1, border_radius=18)
        self.text(f"{mode.upper()} LEADERBOARD", 22, TEXT, midtop=(rect.centerx, rect.top + 16))
        row_h = (rect.height - 70) / rows
        y = rect.top + 58 + row_h / 2
        if not entries:
            self.text("No scores yet. Be the first!", 18, DIM, center=(rect.centerx, rect.top + 110))
        for i in range(rows):
            if i < len(entries):
                e = entries[i]
                new = id(e) in new_ids
                if new:   # the score that was just set
                    glow = 0.5 + 0.5 * math.sin(self.t * 5)
                    band = pygame.Rect(rect.x + 10, int(y - row_h / 2) + 2, rect.width - 20, int(row_h) - 4)
                    pygame.draw.rect(self.screen, lerp(PANEL, (255, 196, 0), 0.25 + 0.2 * glow), band, border_radius=8)
                gold = (255, 196, 0) if i == 0 else TEXT
                self.text(f"{i + 1}.", 18, DIM, midright=(rect.x + 44, y))
                score = self.text(f"{e['score']:,}", 20, gold, midright=(rect.x + 262, y))
                room, size = score.left - 8 - (rect.x + 56), 20
                while size > 11 and self.font(size).size(e["name"])[0] > room:
                    size -= 1
                self.text(e["name"], size, gold, midleft=(rect.x + 56, y))
                self.text(f"{e.get('targets', 0)} hit  {e.get('accuracy', 0)}%", 15, DIM,
                          midright=(rect.right - 16, y + 1))
            else:
                self.text(f"{i + 1}.", 18, lerp(DIM, PANEL, 0.5), midright=(rect.x + 44, y))
                self.text("---", 18, lerp(DIM, PANEL, 0.5), midleft=(rect.x + 56, y))
            y += row_h

    def draw_board_screen(self):
        """Menu: L shows the chosen mode's leaderboard over the menu."""
        self.overlay.fill((8, 11, 20, 250))
        self.screen.blit(self.overlay, (C.ARENA_X - self.OVERLAY_PAD, C.ARENA_Y - self.OVERLAY_PAD))
        rect = pygame.Rect(0, 0, 390, C.ARENA_H - 110)
        rect.center = (C.ARENA_X + C.ARENA_W // 2, C.ARENA_Y + C.ARENA_H // 2 - 14)
        self.draw_leaderboard(rect, self.board["mode"], self.board["entries"])
        self.text("Left / Right: other mode      L: close      Enter: play", 18, DIM,
                  center=(rect.centerx, rect.bottom + 26))

    def _draw_faded(self, alpha, draw):
        """Run draw() at the given opacity (0-1): it draws onto a see-through layer that is then
        laid over the canvas, so whole panels can fade in."""
        if alpha <= 0:
            return
        if alpha >= 1:
            draw()
            return
        if getattr(self, "_layer", None) is None or self._layer.get_size() != self.screen.get_size():
            self._layer = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        self._layer.fill((0, 0, 0, 0))
        canvas, self.screen = self.screen, self._layer
        try:
            draw()
        finally:
            self.screen = canvas
        self._layer.set_alpha(int(255 * alpha))
        self.screen.blit(self._layer, (0, 0))

    def draw_naming(self):
        """After a round: each player types a name for their (already saved) score."""
        p, typed, rank, more = self.board["naming"]
        self.overlay.fill((8, 11, 20, 170))
        self.screen.blit(self.overlay, (C.ARENA_X - self.OVERLAY_PAD, C.ARENA_Y - self.OVERLAY_PAD))
        cx, cy = C.ARENA_X + C.ARENA_W // 2, C.ARENA_Y + C.ARENA_H // 2
        n = C.LEADERBOARD_NAME_LEN
        box = pygame.Rect(0, 0, max(520, min(760, 120 + n * 64)), 300)
        box.center = (cx, cy)
        pygame.draw.rect(self.screen, PANEL, box, border_radius=22)
        pygame.draw.rect(self.screen, p.color, box, 3, border_radius=22)
        top = rank <= self.board["size"]   # made the list on screen
        self.text("NEW HIGH SCORE!" if top else "GOOD GAME!", 40, (255, 196, 0) if top else TEXT,
                  center=(cx, box.top + 46))
        self.text(f"{p.name}   {points_label(p.score)}   #{rank} in {self.board['mode']}", 22, p.color,
                  center=(cx, box.top + 94))
        gap = 14 if n <= 4 else 8
        size = max(28, min(62, (box.width - 60 - (n - 1) * gap) // n))   # letter boxes fit the panel
        letter = max(20, int(size * 0.72))
        x = cx - (n * size + (n - 1) * gap) // 2
        for i in range(n):   # one box per letter; the next one to type blinks
            slot = pygame.Rect(x + i * (size + gap), box.top + 128, size, size + 10)
            current = i == len(typed) and int(self.t * 2.5) % 2 == 0
            pygame.draw.rect(self.screen, (32, 41, 64), slot, border_radius=10)
            pygame.draw.rect(self.screen, TEXT if current else BORDER, slot, 3 if current else 1, border_radius=10)
            if i < len(typed):
                self.text(typed[i], letter, TEXT, center=slot.center)
        self.text("Type your name, then press Enter", 20, DIM, center=(cx, box.bottom - 56))
        note = f"(then {self.board_next_name(more)})" if more else "Backspace to fix a letter"
        self.text(note, 16, lerp(DIM, PANEL, 0.3), center=(cx, box.bottom - 28))

    def board_next_name(self, more):
        return "the next player" if more == 1 else f"{more} more players"

    def draw_over(self, game):
        self._dim_arena()
        if self._confetti:
            clip = self.screen.get_clip()
            self.screen.set_clip(pygame.Rect(C.ARENA_X, C.ARENA_Y, C.ARENA_W, C.ARENA_H))
            self._draw_confetti()
            self.screen.set_clip(clip)
        board = self.board
        # The results start in the middle. After LEADERBOARD_DELAY the leaderboard fades in on the
        # right while the results glide left to make room.
        shown = board["shown"] if board else 0.0
        glide = shown * shown * (3 - 2 * shown)            # ease in and out
        cx = C.ARENA_X + int(C.ARENA_W * (0.5 + (0.34 - 0.5) * glide))
        if shown > 0:
            rect = pygame.Rect(0, 0, 370, C.ARENA_H - 60)
            rect.center = (C.ARENA_X + int(C.ARENA_W * 0.81), C.ARENA_Y + C.ARENA_H // 2)
            self._draw_faded(shown, lambda: self.draw_leaderboard(rect, board["mode"], board["entries"],
                                                                  board["new"]))
        y = C.ARENA_Y + 140
        self.text("TIME!", 64, TEXT, center=(cx, y))
        if len(game.players) == 1:
            p = game.players[0]
            self.text(points_label(self._counted(p.score)), 44, p.color, center=(cx, y + 70))
            self.text(f"{p.targets} target{'' if p.targets == 1 else 's'} hit   {p.shots} shots   "
                      f"{p.accuracy}% accuracy", 26, TEXT, center=(cx, y + 140))
            if C.STREAK:
                self.text(f"Best streak: {p.best_streak} hits in a row", 24, DIM, center=(cx, y + 185))
        else:
            winners = game.winners()
            if len(winners) == 1:
                won = self.text(f"{winners[0].name} wins", 40, winners[0].color, center=(cx, y + 65))
                if C.LEAD_CROWN:
                    self.draw_crown((won.left - 34, won.centery), 40, (255, 196, 0))
            else:
                self.text("It's a tie: " + ", ".join(p.name for p in winners), 36, TEXT, center=(cx, y + 65))
            y += 150
            for rank, p in enumerate(game.ranking(), 1):
                self.text(f"{rank}.", 26, DIM, midright=(cx - 240, y))
                draw_shape(self.screen, p.shape, p.color, (cx - 210, y), 13)
                self.text(p.name, 26, TEXT, midleft=(cx - 180, y))
                self.text(points_label(self._counted(p.score, 0.15 * rank)), 26, p.color, midleft=(cx - 100, y))
                streak = f"   best streak {p.best_streak}" if C.STREAK else ""
                self.text(f"{p.targets} hit   {p.accuracy}%{streak}", 20, DIM, midleft=(cx + 100, y + 2))
                y += 50
        if board and shown < 1.0 and not (shown > 0 and board["naming"]):
            if shown == 0:   # still waiting for the leaderboard
                self.text("Enter: show the leaderboard now", 18, DIM, center=(cx, C.ARENA_Y + C.ARENA_H - 50))
            return
        if board and board["naming"]:   # typing initials comes first; no restart until it is done
            self._draw_faded(shown, self.draw_naming)
            return
        if int(self.t * 1.5) % 2 == 0:
            self.text("Press ENTER to play again", 32, TEXT, center=(cx, C.ARENA_Y + C.ARENA_H - 90))
        if len(C.MODES) > 1:
            self.text("Tab: back to the menu to change mode", 18, DIM, center=(cx, C.ARENA_Y + C.ARENA_H - 50))
