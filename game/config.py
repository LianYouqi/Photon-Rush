"""Tunable constants. Distances are in logical pixels."""

# Window (the display is scaled to fit the real screen)
WINDOW_W, WINDOW_H = 1000, 920
ARENA = 760                    # arena is a square, ARENA x ARENA
ARENA_X, ARENA_Y = 120, 70     # top-left of the arena in the window

# Rules
ROUND_SECONDS = 90
RESPAWN_SECONDS = 1.5
SPAWN_PROTECT = 1.0            # invulnerable (and visibly blinking) after respawn
FIRE_COOLDOWN = 0.35
BEAM_SECONDS = 0.15            # how long a laser stays on screen

# Blasters
BODY_RADIUS = 22
HIT_RADIUS = 26
AIM_LIMIT = 75                 # degrees either side of straight-inward
EDGE_MARGIN = 40               # keeps blasters off the arena corners

# Audio (files go in assets/sounds and assets/music, see assets/README.md)
SFX_VOLUME = 0.8               # 0.0 - 1.0
MUSIC_VOLUME = 0.5             # 0.0 - 1.0

# Visual feedback
EFFECTS = True                 # particles, popups, screen shake, flashes
SHAKE_SHOT = 2                 # screen shake strength (px) when firing
SHAKE_HIT = 5                  # ... when a target is hit
SHAKE_KILL = 9                 # ... when a player is eliminated
SHAKE_DECAY = 30               # how fast shake dies down (px/s)
TARGET_COLOR = (235, 64, 52)

# Aim guide: dashed line showing where the laser will go
AIM_GUIDE = True               # set False to hide it
AIM_DASH = 14                  # length of each dash
AIM_GAP = 10                   # space between dashes
AIM_GUIDE_SPEED = 70           # px/s the dashes march toward the target; 0 = still

# Which edge the shooter sits on in single-player mode: "top", "bottom", "left" or "right".
# (In 2-4 player mode each player uses the edge listed in PLAYERS below.)
# Note: with "left" or "right" the track runs up/down, so the slide keys
# (A/D for P1) move the blaster up/down on screen.
SOLO_EDGE = "bottom"

# Targets (single-player mode: the only things to shoot at)
TARGET_COUNT = 4               # on screen at once
TARGET_RADIUS = 24
TARGET_MARGIN = 80             # targets stay this far inside the arena edges
TARGET_SPEED = (30, 80)        # px/s, min and max
TARGET_LIFE = (5.0, 8.0)       # seconds before an unhit target vanishes
TARGET_SPAWN_DELAY = 0.35      # pause before a replacement appears
POP_SECONDS = 0.35             # length of the hit burst effect

# Physical blasters (used with: python -m game --input hub)
# Bluetooth name of each player's hub, in player order. A new Pybricks hub is called
# "Pybricks Hub"; give each hub its own name in Pybricks Code before using several.
HUB_NAMES = ["Pybricks Hub"]

# Player look and placement: (name, color, shape, edge of the arena)
PLAYERS = [
    ("P1", (66, 133, 244), "circle", "top"),
    ("P2", (255, 152, 0), "square", "right"),
    ("P3", (52, 199, 89), "triangle", "bottom"),
    ("P4", (171, 71, 188), "diamond", "left"),
]
