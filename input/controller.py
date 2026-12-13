"""Controller interface.

A controller turns one physical (or simulated) blaster into a ControllerState.
The game only ever sees ControllerState, so a hub-backed controller can later
replace KeyboardController without touching the game code.
"""

from dataclasses import dataclass

import pygame


@dataclass
class ControllerState:
    slide: float = 0.5   # 0..1 position along the track
    aim: float = 0.0     # degrees from straight-inward; positive = clockwise
    fire: bool = False   # True while the trigger is held


class Controller:
    def poll(self, dt: float) -> ControllerState:
        raise NotImplementedError

    def close(self) -> None:
        pass


@dataclass(frozen=True)
class KeyMap:
    slide_neg: int  # slide toward the start of the track (left / up on screen)
    slide_pos: int  # slide toward the end of the track (right / down on screen)
    aim_ccw: int
    aim_cw: int
    fire: int
    label: str      # shown on the ready screen when the slide is on

    def describe(self, slide=True):
        """The controls as shown on the ready screen. With the slide off, the slide keys turn
        the blaster (the aim keys still work too, but the shorter hint is easier to read)."""
        if slide:
            return self.label
        name = lambda k: pygame.key.name(k).upper()
        return f"{name(self.slide_neg)} / {name(self.slide_pos)} aim    {name(self.fire)} fire"


# One keymap per player, in player order (P1 left, P2 right, both on the bottom). Both players use
# horizontal tracks, so the slide keys move the blaster left and right on screen.
KEYMAPS = [
    KeyMap(pygame.K_a, pygame.K_d, pygame.K_q, pygame.K_e, pygame.K_s,
           "A / D slide    Q / E aim    S fire"),
    KeyMap(pygame.K_j, pygame.K_l, pygame.K_u, pygame.K_o, pygame.K_k,
           "J / L slide    U / O aim    K fire"),
]

# Testing keys for each player's laser size, in player order: (shrink, grow, label).
# Active when config.LASER_SIZE_KEYS is True; they work with the keyboard or the blasters.
LASER_KEYS = [
    (pygame.K_1, pygame.K_2, "1 / 2"),
    (pygame.K_9, pygame.K_0, "9 / 0"),
]

# Testing: fewer / more wall bounces for each player's laser (with config.LASER_BOUNCE_KEYS).
BOUNCE_KEYS = [
    (pygame.K_3, pygame.K_4, "3 / 4"),
    (pygame.K_7, pygame.K_8, "7 / 8"),
]


class KeyboardController(Controller):
    """Keyboard stand-in for a blaster. Keys move the slide/aim at a fixed
    speed; a real blaster will report absolute positions instead."""

    SLIDE_SPEED = 0.55   # fraction of the track per second
    AIM_SPEED = 110.0    # degrees per second

    def __init__(self, keymap: KeyMap, aim_limit: float = 75.0, slide: bool = True):
        self.keymap = keymap
        self.aim_limit = aim_limit
        self.slide = slide      # False: the slide keys turn the blaster instead
        self.state = ControllerState()

    def poll(self, dt: float) -> ControllerState:
        keys = pygame.key.get_pressed()
        km, s = self.keymap, self.state
        turn = keys[km.aim_cw] - keys[km.aim_ccw]
        if self.slide:
            s.slide += (keys[km.slide_pos] - keys[km.slide_neg]) * self.SLIDE_SPEED * dt
            s.slide = min(1.0, max(0.0, s.slide))
        else:
            # Left slide key turns anticlockwise (aim moves left), right key clockwise.
            turn = max(-1, min(1, turn + keys[km.slide_pos] - keys[km.slide_neg]))
        s.aim += turn * self.AIM_SPEED * dt
        s.aim = min(self.aim_limit, max(-self.aim_limit, s.aim))
        s.fire = bool(keys[km.fire])
        return s
