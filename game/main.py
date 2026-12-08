"""Entry point: python -m game [--players N] [--time SECONDS] [--input keyboard|hub]"""

import argparse
import runpy

import pygame

from input.controller import KEYMAPS, LASER_KEYS, KeyboardController
from input.hub_controller import HubController, load_calibration

from . import config as C
from .audio import AudioManager
from .effects import Effects
from .model import Game
from .render import Renderer

# The settings F5 re-reads from config.py while the game runs.
RELOADABLE = ("TARGET_TYPES", "TARGET_RAMP", "TARGET_RAMP_SIZE", "TARGET_RAMP_SPEED", "TARGET_MIN_RADIUS")


def build_controller(i, source):
    """The controller for player i: the keyboard, or a physical blaster if config.HUB_NAMES has one."""
    if source == "hub" and i < len(C.HUB_NAMES):
        name = C.HUB_NAMES[i]
        calibration, found = load_calibration(name)
        if not found:
            print(f"No calibration saved for hub '{name}', using defaults. "
                  f"Run: python tools/calibrate_blaster.py --name \"{name}\"")
        return HubController(name, calibration, aim_limit=C.AIM_LIMIT, overtravel=C.OVERTRAVEL_ALLOWANCE)
    if source == "hub":
        print(f"No hub configured for P{i + 1} (see HUB_NAMES in game/config.py); using the keyboard.")
    return KeyboardController(KEYMAPS[i], C.AIM_LIMIT, slide=C.SLIDE)


def build_controllers(n_players, source):
    return [build_controller(i, source) for i in range(n_players)]


class App:
    """The running program: menu (game mode choice), controllers, game, feedback and drawing."""

    def __init__(self, screen, players=1, round_seconds=C.ROUND_SECONDS, source="keyboard"):
        self.source = source
        self.round_seconds = round_seconds
        self.mode_index = next((i for i, m in enumerate(C.MODES) if m[1] == players), 0)
        # Controllers are created the first time a player is needed and then kept, so
        # switching modes back and forth never reconnects a hub.
        self.controllers = {}
        self.game = self._new_game()
        self.renderer = Renderer(screen)
        self.audio = AudioManager()
        self.effects = Effects()

    @property
    def mode(self):
        return C.MODES[self.mode_index]

    def _new_game(self):
        return Game(self.mode[1], self.round_seconds)

    def controller(self, i):
        if i not in self.controllers:
            self.controllers[i] = build_controller(i, self.source)
        return self.controllers[i]

    def change_mode(self, step):
        """Menu only: select the previous (-1) or next (+1) game mode and set up a fresh game."""
        if self.game.phase != "ready" or len(C.MODES) < 2:
            return
        self.mode_index = (self.mode_index + step) % len(C.MODES)
        self.game = self._new_game()

    def handle_key(self, key):
        phase = self.game.phase
        if key == pygame.K_m:
            self.audio.toggle_mute()
        elif key == pygame.K_F5:
            self.reload_target_settings()
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER) and phase != "playing":
            self.game.start()
        elif key in (pygame.K_LEFT, pygame.K_UP):
            self.change_mode(-1)
        elif key in (pygame.K_RIGHT, pygame.K_DOWN):
            self.change_mode(+1)
        elif key == pygame.K_TAB and phase == "over":
            self.game = self._new_game()       # back to the menu, same mode selected
        elif C.LASER_SIZE_KEYS:
            # Testing: each player's own keys resize only that player's laser.
            for p, (shrink, grow, _label) in zip(self.game.players, LASER_KEYS):
                if key == shrink:
                    self.game.change_laser_width(p.idx, -1)
                elif key == grow:
                    self.game.change_laser_width(p.idx, +1)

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
            self.game.load_target_types(
                fresh["TARGET_TYPES"],
                (fresh["TARGET_RAMP"], fresh["TARGET_RAMP_SIZE"], fresh["TARGET_RAMP_SPEED"]))
        except Exception as exc:   # includes syntax errors in config.py
            print(f"Target settings NOT reloaded: {exc}")
            self.renderer.notify("config.py has an error; targets unchanged (details in the terminal)", 5)
            return
        for name in RELOADABLE:    # so a new game (mode change, Tab) keeps them too
            setattr(C, name, fresh[name])
        print("Target settings reloaded from config.py")
        self.renderer.notify("Target settings reloaded from config.py")

    def frame(self, dt):
        """Advance the game by dt seconds and draw it (the caller flips the display)."""
        game = self.game
        game.update(dt, [self.controller(i).poll(dt) for i in range(len(game.players))])
        self.audio.update(game)
        self.audio.handle(game.events)
        self.effects.handle(game.events, game)
        self.effects.update(dt)
        game.events.clear()
        self.renderer.draw(game, dt, self.effects, self.mode_index)

    def close(self):
        for c in self.controllers.values():
            c.close()
        self.audio.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tabletop Laser Arena")
    parser.add_argument("--players", type=int, default=1, choices=sorted({m[1] for m in C.MODES}),
                        help="game mode to start on: 1 = solo (default), 2 = two players. "
                             "You can change it on the menu.")
    parser.add_argument("--time", type=float, default=C.ROUND_SECONDS, help="round length in seconds")
    parser.add_argument("--input", choices=["keyboard", "hub"], default="keyboard",
                        help="keyboard (default) or physical blasters over Bluetooth")
    args = parser.parse_args(argv)

    pygame.init()
    screen = pygame.display.set_mode((C.WINDOW_W, C.WINDOW_H), pygame.SCALED | pygame.RESIZABLE, vsync=1)
    pygame.display.set_caption("Tabletop Laser Arena")
    clock = pygame.time.Clock()
    app = App(screen, args.players, args.time, args.input)

    running = True
    while running:
        dt = min(0.05, clock.tick(120) / 1000)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                else:
                    app.handle_key(event.key)
        app.frame(dt)
        pygame.display.flip()

    app.close()
    pygame.quit()


if __name__ == "__main__":
    main()
