"""Entry point: python -m game [--players N] [--time SECONDS] [--input keyboard|hub]"""

import argparse
import os
import runpy
import warnings

# Smooth (not blocky) scaling when the window is shrunk or enlarged to fit the screen.
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "linear")

import pygame  # noqa: E402  (must come after the scaling setting above)

from input.controller import BOUNCE_KEYS, KEYMAPS, LASER_KEYS, KeyboardController
from input.hub_controller import HubController, HubLink, calibration_key, load_calibration

from . import config as C
from .audio import AudioManager
from .effects import Effects
from .leaderboard import NAME_CHARS, Leaderboard, clean_name
from .model import Game, check_ability_type
from .render import Renderer

# The settings F5 re-reads from config.py while the game runs.
RELOADABLE = ("TARGET_TYPES", "TARGET_RAMP", "TARGET_RAMP_SIZE", "TARGET_RAMP_SPEED", "TARGET_MIN_RADIUS",
              "ABILITY_TYPES", "FINAL_RUSH_SECONDS", "FINAL_RUSH_TYPES", "FINAL_RUSH_SPEED")


def build_controller(i, source, links=None):
    """The controller for player i: the keyboard, or a blaster on the hub if config.HUB_BLASTERS
    has one for this player. `links` holds the hub connection, so both players share one."""
    if source == "hub" and i < len(C.HUB_BLASTERS):
        name, blaster = C.HUB_NAME, C.HUB_BLASTERS[i]
        links = {} if links is None else links
        if name not in links:
            links[name] = HubLink(name)
        calibration, found = load_calibration(calibration_key(name, blaster))
        if not found:
            print(f"No calibration saved for the {blaster} blaster, using defaults. "
                  f"Run: python tools/calibrate_blaster.py --blaster {blaster}")
        return HubController(name, blaster, calibration, link=links[name],
                             aim_limit=C.AIM_LIMIT, overtravel=C.OVERTRAVEL_ALLOWANCE,
                             smoothing=(C.AIM_SMOOTH_MIN_CUTOFF, C.AIM_SMOOTH_BETA) if C.AIM_SMOOTHING else None)
    if source == "hub":
        print(f"No blaster configured for P{i + 1} (see HUB_BLASTERS in game/config.py); using the keyboard.")
    return KeyboardController(KEYMAPS[i], C.AIM_LIMIT, slide=C.SLIDE)


class App:
    """The running program: menu (game mode choice), controllers, game, feedback and drawing."""

    def __init__(self, screen, players=1, round_seconds=C.ROUND_SECONDS, source="keyboard"):
        self.source = source
        self.round_seconds = round_seconds
        self.mode_index = next((i for i, m in enumerate(C.MODES) if m[1] == players), 0)
        # Controllers are created the first time a player is needed and then kept, so
        # switching modes back and forth never reconnects a hub.
        self.controllers = {}
        self.links = {}          # hub name -> HubLink, shared by the players on that hub
        self.paused = False      # P during a round: everything stops until P is pressed again
        self.admin = False       # ADMIN_KEY unlocks the laser size and bounce keys
        # Leaderboard: after a round, players who made the list type initials one at a time.
        self.board = Leaderboard() if C.LEADERBOARD else None
        self.board_open = False  # menu: L shows the leaderboard of the chosen mode
        self.naming = []         # (player, saved entry) still to type initials, best first
        self.typed = ""          # initials typed so far for naming[0]
        self.new_entries = []    # entries saved after the last round (highlighted)
        self.over_time = 0.0     # seconds since the round ended (the leaderboard waits, then fades in)
        self._round_scored = False
        self.game = self._new_game()
        self.renderer = Renderer(screen)
        self.audio = AudioManager()
        self.effects = Effects()

    @property
    def mode(self):
        return C.MODES[min(self.mode_index, len(C.MODES) - 1)]

    def _new_game(self):
        return Game(self.mode[1], self.round_seconds)

    def controller(self, i):
        if i not in self.controllers:
            self.controllers[i] = build_controller(i, self.source, self.links)
        return self.controllers[i]

    def change_mode(self, step):
        """Menu only: select the previous (-1) or next (+1) game mode and set up a fresh game."""
        if self.game.phase != "ready":
            return
        self.mode_index = (self.mode_index + step) % len(C.MODES)
        self.game = self._new_game()

    # ---- leaderboard -----------------------------------------------------
    def _round_over(self):
        """The round just ended: save EVERY player's result right away (named P1 / P2 for now,
        so nothing is lost if nobody types), then queue each player to type initials."""
        self.new_entries, self.typed, self.naming, self.over_time = [], "", [], 0.0
        if not self.board:
            return
        if self.game.ended_early and not C.LEADERBOARD_SAVE_ENDED:
            self.renderer.notify("Round ended early: scores not saved to the leaderboard", 4.0)
            return
        for p in self.game.ranking():
            entry = self.board.add(self.mode[0], p.name, p.score, targets=p.targets, shots=p.shots,
                                   accuracy=p.accuracy, best_streak=p.best_streak)
            self.new_entries.append(entry)
            self.naming.append((p, entry))

    @property
    def board_shown(self):
        """0 before the leaderboard appears after a round, rising to 1 as it fades in."""
        if self.over_time >= C.LEADERBOARD_DELAY + max(0.0, C.LEADERBOARD_FADE):
            return 1.0
        if C.LEADERBOARD_FADE <= 0:
            return 0.0
        return min(1.0, max(0.0, (self.over_time - C.LEADERBOARD_DELAY) / C.LEADERBOARD_FADE))

    def _type_initials(self, key, text):
        """Keys while a player is typing initials: letters/digits, Backspace, Enter to save.
        The entry is already saved; this only renames it."""
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            p, entry = self.naming.pop(0)
            self.board.rename(entry, clean_name(self.typed, p.name))
            self.typed = ""
        elif key == pygame.K_BACKSPACE:
            self.typed = self.typed[:-1]
        elif text and len(self.typed) < C.LEADERBOARD_NAME_LEN and text.upper() in NAME_CHARS:
            self.typed += text.upper()

    def board_view(self):
        """What the renderer needs to draw the leaderboard, or None with the leaderboard off."""
        if not self.board:
            return None
        mode = self.mode[0]
        naming = None
        if self.naming:
            p, entry = self.naming[0]
            naming = (p, self.typed, self.board.rank(mode, entry), len(self.naming) - 1)
        return {"mode": mode, "entries": self.board.top(mode), "new": [id(e) for e in self.new_entries],
                "open": self.board_open, "naming": naming, "shown": self.board_shown,
                "size": self.board.size}

    def handle_key(self, key, text=""):
        """`text` is the character the key types (pygame's event.unicode), used for initials."""
        phase = self.game.phase
        if phase == "over" and self.board and self.board_shown < 1.0:
            # Before the leaderboard has appeared, Enter / Tab just bring it in now (so nobody
            # restarts before typing initials); other keys wait.
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB):
                self.over_time = max(self.over_time, C.LEADERBOARD_DELAY + C.LEADERBOARD_FADE)
            elif key == pygame.K_m:
                self.audio.toggle_mute()
            return
        if self.naming and phase == "over":
            self._type_initials(key, text)
            return
        if key == pygame.key.key_code(C.ADMIN_KEY):
            self.admin = not self.admin
            self.renderer.admin = self.admin
            self.renderer.notify("Admin controls unlocked" if self.admin else "Admin controls locked", 2.0)
        elif key == pygame.key.key_code(C.RESTART_KEY) and phase == "playing":
            self.restart_round()
        elif key == pygame.key.key_code(C.END_ROUND_KEY) and phase == "playing":
            self.set_paused(False)
            self.game.end_round(early=True)   # straight to the results (saved only if LEADERBOARD_SAVE_ENDED)
        elif key == pygame.K_p and phase == "playing":
            self.set_paused(not self.paused)
        elif key == pygame.K_m:
            self.audio.toggle_mute()
        elif self.paused:
            return               # while paused only P (resume), Backspace (end), M, F11 and Esc do anything
        elif key == pygame.K_F5:
            self.reload_target_settings()
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER) and phase != "playing":
            self.board_open = False
            self.game.start()
        elif key == pygame.K_l and phase == "ready" and self.board:
            self.board_open = not self.board_open
        elif key in (pygame.K_LEFT, pygame.K_UP):
            self.change_mode(-1)
        elif key in (pygame.K_RIGHT, pygame.K_DOWN):
            self.change_mode(+1)
        elif key == pygame.K_TAB and phase == "over":
            self.game = self._new_game()       # back to the menu, same mode selected
        elif self.admin:
            self._testing_keys(key)

    def restart_round(self):
        """RESTART_KEY: throw the current round away (nothing is saved) and start it again.
        Laser sizes and bounces set with the admin keys are kept."""
        self.set_paused(False)
        self.effects = Effects()
        self.game.start()
        self.renderer.notify("Round restarted", 1.5)

    def _testing_keys(self, key):
        """Admin keys (only after ADMIN_KEY): each player's own keys change only that
        player's laser: its size (LASER_SIZE_KEYS) and its wall bounces (LASER_BOUNCE_KEYS)."""
        for p in self.game.players:
            if C.LASER_SIZE_KEYS and p.idx < len(LASER_KEYS):
                shrink, grow, _label = LASER_KEYS[p.idx]
                if key in (shrink, grow):
                    self.game.change_laser_width(p.idx, -1 if key == shrink else +1)
            if C.LASER_BOUNCE_KEYS and p.idx < len(BOUNCE_KEYS):
                fewer, more, _label = BOUNCE_KEYS[p.idx]
                if key in (fewer, more):
                    n = self.game.change_bounces(p.idx, -1 if key == fewer else +1)
                    extra = " (+ricochet)" if p.has("ricochet") else ""
                    self.renderer.notify(f"{p.name} laser bounces: {n}{extra}", 1.5)

    def reload_target_settings(self):
        """F5: re-read the target settings from config.py and use them right away (for
        targets that appear from now on). Only the RELOADABLE settings change. A mistake in
        config.py is reported and the current settings are kept, so the game never crashes."""
        try:
            fresh = runpy.run_path(C.__file__)
            missing = [name for name in RELOADABLE if name not in fresh]
            if missing:
                raise ValueError(f"config.py has no {', '.join(missing)}")
            min_r = fresh["TARGET_MIN_RADIUS"]
            if not isinstance(min_r, (int, float)) or isinstance(min_r, bool) or min_r <= 0:
                raise ValueError(f"TARGET_MIN_RADIUS must be a number above 0, got {min_r!r}")
            for name in ("FINAL_RUSH_SECONDS", "FINAL_RUSH_SPEED"):
                v = fresh[name]
                if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
                    raise ValueError(f"{name} must be a number, 0 or more, got {v!r}")
            if not isinstance(fresh["FINAL_RUSH_TYPES"], (list, tuple)):
                raise ValueError("FINAL_RUSH_TYPES must be a list of target type names")
            abilities = {n: check_ability_type(n, p) for n, p in fresh["ABILITY_TYPES"].items()}   # check first
            self.game.load_target_types(
                fresh["TARGET_TYPES"],
                (fresh["TARGET_RAMP"], fresh["TARGET_RAMP_SIZE"], fresh["TARGET_RAMP_SPEED"]))
            self.game.load_ability_types(abilities)
        except Exception as exc:   # includes syntax errors in config.py
            print(f"Target settings NOT reloaded: {exc}")
            self.renderer.notify("config.py has an error; targets unchanged (details in the terminal)", 5)
            return
        for name in RELOADABLE:    # so a new game (mode change, Tab) keeps them too
            setattr(C, name, fresh[name])
        print("Target settings reloaded from config.py")
        self.renderer.notify("Target settings reloaded from config.py")

    def set_paused(self, paused):
        self.paused = paused
        self.audio.set_paused(paused)

    def input_status(self):
        """Per player: None for the keyboard, or (state, words) for a blaster's link (see
        HubController.status), so the screen can say when a blaster is not connected."""
        out = []
        for i in range(len(self.game.players)):
            c = self.controllers.get(i)
            out.append(c.status() if hasattr(c, "status") else None)
        return out

    def frame(self, dt):
        """Advance the game by dt seconds and draw it (the caller flips the display)."""
        game = self.game
        self.renderer.inputs = self.input_status()
        if self.paused:
            if game.phase != "playing":      # the round ended some other way: never stay paused
                self.set_paused(False)
            else:
                # Nothing moves: no update, no effects, no time passes, no blaster input.
                self.renderer.draw(game, 0.0, self.effects, self.mode_index, paused=True)
                return
        game.update(dt, [self.controller(i).poll(dt) for i in range(len(game.players))])
        if game.phase == "over" and not self._round_scored:
            self._round_scored = True
            self._round_over()
        elif game.phase == "over":
            self.over_time += dt
        else:
            self._round_scored = False
        self.renderer.board = self.board_view()
        self.audio.update(game)
        self.audio.handle(game.events, len(game.players))
        self.effects.handle(game.events, game)
        self.effects.update(dt)
        game.events.clear()
        self.renderer.draw(game, dt, self.effects, self.mode_index)

    def close(self):
        for c in self.controllers.values():
            c.close()
        self.audio.close()


ASPECT_RANGE = (4 / 3, 2.4)     # keep the layout sensible even on very square or very wide screens


def apply_aspect():
    """Set the window and arena width from config.ASPECT: width = WINDOW_H x ratio.
    Must run after pygame.init() and before anything is created. Returns the ratio used."""
    ratio = None
    if C.ASPECT == "auto":
        try:
            w, h = pygame.display.get_desktop_sizes()[0]
            ratio = w / h
        except (pygame.error, IndexError, ZeroDivisionError):
            pass
    else:
        try:
            ratio = float(C.ASPECT)
        except (TypeError, ValueError):
            print(f"ASPECT must be \"auto\" or a number like 16/9, got {C.ASPECT!r}; using the fallback")
    ratio = min(ASPECT_RANGE[1], max(ASPECT_RANGE[0], ratio or C.ASPECT_FALLBACK))
    C.WINDOW_W = round(C.WINDOW_H * ratio)
    C.ARENA_W = C.WINDOW_W
    return ratio


def fit_window():
    """If the window is bigger than the screen, shrink it to fit (keeping its shape) and centre
    it. The game still draws at its full size; the graphics card scales the picture."""
    try:
        with warnings.catch_warnings():   # works in this pygame-ce, but it warns about future changes
            warnings.simplefilter("ignore", DeprecationWarning)
            win = pygame.Window.from_display_module()
        dw, dh = pygame.display.get_desktop_sizes()[0]
    except (AttributeError, pygame.error, IndexError):
        return
    # pygame's SCALED mode sets the window's minimum size to the game's size, which silently
    # blocks shrinking it. Lower it, so the window can fit the screen and be dragged smaller.
    win.minimum_size = (C.WINDOW_W // 4, C.WINDOW_H // 4)
    max_w, max_h = dw - 40, dh - 110     # leave room for the taskbar and the window's title bar
    scale = min(1.0, max_w / C.WINDOW_W, max_h / C.WINDOW_H)
    if scale < 1.0:
        win.size = (int(C.WINDOW_W * scale), int(C.WINDOW_H * scale))
        win.position = pygame.WINDOWPOS_CENTERED


def main(argv=None):
    parser = argparse.ArgumentParser(description="Photon Rush")
    parser.add_argument("--players", type=int, default=1, choices=sorted({m[1] for m in C.MODES}),
                        help="game mode to start on: 1 = solo (default), 2 = Double (two players). "
                             "You can change it on the menu.")
    parser.add_argument("--time", type=float, default=C.ROUND_SECONDS, help="round length in seconds")
    parser.add_argument("--input", choices=["keyboard", "hub"], default="keyboard",
                        help="keyboard (default) or physical blasters over Bluetooth")
    args = parser.parse_args(argv)

    pygame.init()
    apply_aspect()
    # SCALED: the game always draws at WINDOW_W x WINDOW_H and the picture is scaled to whatever
    # size the window is (letterboxed if you drag it to another shape; F11 = fullscreen).
    screen = pygame.display.set_mode((C.WINDOW_W, C.WINDOW_H), pygame.SCALED | pygame.RESIZABLE, vsync=1)
    fit_window()
    pygame.display.set_caption("Photon Rush")
    clock = pygame.time.Clock()
    app = App(screen, args.players, args.time, args.input)

    running = True
    while running:
        dt = min(0.05, clock.tick(120) / 1000)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:   # quits, even while paused
                    running = False
                elif event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                else:
                    app.handle_key(event.key, event.unicode)
        app.frame(dt)
        pygame.display.flip()

    app.close()
    pygame.quit()


if __name__ == "__main__":
    main()
