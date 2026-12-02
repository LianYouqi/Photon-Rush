"""Entry point: python -m game [--players N] [--time SECONDS]"""

import argparse

import pygame

from input.controller import KEYMAPS, KeyboardController
from input.hub_controller import HubController, load_calibration

from . import config as C
from .audio import AudioManager
from .effects import Effects
from .model import Game
from .render import Renderer


def build_controllers(n_players, source):
    """One controller per player: keyboard, or a physical blaster per entry in config.HUB_NAMES."""
    controllers = []
    for i in range(n_players):
        if source == "hub" and i < len(C.HUB_NAMES):
            name = C.HUB_NAMES[i]
            calibration, found = load_calibration(name)
            if not found:
                print(f"No calibration saved for hub '{name}', using defaults. "
                      f"Run: python tools/calibrate_blaster.py --name \"{name}\"")
            controllers.append(HubController(name, calibration))
        else:
            if source == "hub":
                print(f"No hub configured for P{i + 1} (see HUB_NAMES in game/config.py); using the keyboard.")
            controllers.append(KeyboardController(KEYMAPS[i], C.AIM_LIMIT))
    return controllers


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tabletop Laser Arena")
    parser.add_argument("--players", type=int, default=1, choices=range(1, 3),
                        help="1 = solo (default); 2 = two players across from each other race for the same targets")
    parser.add_argument("--time", type=float, default=C.ROUND_SECONDS, help="round length in seconds")
    parser.add_argument("--input", choices=["keyboard", "hub"], default="keyboard",
                        help="keyboard (default) or physical blasters over Bluetooth")
    args = parser.parse_args(argv)

    pygame.init()
    screen = pygame.display.set_mode((C.WINDOW_W, C.WINDOW_H), pygame.SCALED | pygame.RESIZABLE, vsync=1)
    pygame.display.set_caption("Tabletop Laser Arena")
    clock = pygame.time.Clock()

    game = Game(args.players, args.time)
    controllers = build_controllers(args.players, args.input)
    renderer = Renderer(screen)
    audio = AudioManager()
    effects = Effects()

    running = True
    while running:
        dt = min(0.05, clock.tick(120) / 1000)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_m:
                    audio.toggle_mute()
                elif event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and game.phase != "playing":
                    game.start()

        game.update(dt, [c.poll(dt) for c in controllers])
        audio.update(game)
        audio.handle(game.events)
        effects.handle(game.events, game)
        effects.update(dt)
        game.events.clear()
        renderer.draw(game, dt, effects)
        pygame.display.flip()

    for c in controllers:
        c.close()
    audio.close()
    pygame.quit()


if __name__ == "__main__":
    main()
