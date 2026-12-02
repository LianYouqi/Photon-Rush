"""Tunable constants. Distances are in logical pixels."""

# Window (the display is scaled to fit the real screen)
WINDOW_W, WINDOW_H = 1000, 920
ARENA = 760                    # arena is a square, ARENA x ARENA
ARENA_X, ARENA_Y = 120, 70     # top-left of the arena in the window

# Game modes shown on the menu: (name, number of players, one-line description).
# Add a line here to add a menu entry; the number of players must not exceed len(PLAYERS).
MODES = [
    ("Solo", 1, "Hit as many targets as you can before time runs out"),
    ("Two Players", 2, "Face off across the arena and race for the same targets"),
]

# Rules
ROUND_SECONDS = 90
FIRE_COOLDOWN = 0.35
BEAM_SECONDS = 0.15            # how long a laser stays on screen

# Laser size: the beam's width in px. What you see is the hitbox, so a wider laser
# also hits targets it only passes near. Each player has their own size.
LASER_WIDTHS = [6, 6]          # starting width for P1, P2
LASER_WIDTH_MIN = 2
LASER_WIDTH_MAX = 100
LASER_WIDTH_STEP = 4           # change per key press
LASER_SIZE_KEYS = True         # testing: 1 / 2 shrink / grow P1's laser, 9 / 0 shrink / grow P2's

# Piercing: a piercing laser goes through targets to the wall and pops EVERY target
# its beam touches (wider beam = more targets). Off: it stops at the first target.
# Per player, like the width.
LASER_PIERCE = [True, True]    # P1, P2

# Laser color per player: None = the player's own color (blue for P1, orange for P2),
# or an (R, G, B) tuple with each value 0-255, e.g. (0, 255, 120) for green.
# Only the beam and its aim guide change; the blaster and score card keep the player's color.
LASER_COLORS = [(255,255,255), (255,255,255)]    # P1, P2

# Blasters
BODY_RADIUS = 22
AIM_LIMIT = 75                 # degrees either side of straight-inward
EDGE_MARGIN = 40               # keeps blasters off the arena corners

# Audio (files go in assets/sounds and assets/music, see assets/README.md)
SFX_VOLUME = 0.8               # 0.0 - 1.0
MUSIC_VOLUME = 0.5             # 0.0 - 1.0

# Visual feedback
EFFECTS = True                 # particles, popups, screen shake, flashes
SHAKE_SHOT = 2                 # screen shake strength (px) when firing
SHAKE_HIT = 5                  # ... when a target is hit
SHAKE_DECAY = 30               # how fast shake dies down (px/s)
TARGET_COLOR = (235, 64, 52)

# Aim guide: dashed line showing where the laser will go
AIM_GUIDE = True               # set False to hide it
AIM_DASH = 14                  # length of each dash
AIM_GAP = 10                   # space between dashes
AIM_GUIDE_SPEED = 70           # px/s the dashes march toward the target; 0 = still

# Which edge the shooter sits on when playing alone: "top", "bottom", "left" or "right".
# (With two players, each uses the edge listed in PLAYERS below: P1 bottom, P2 top.)
# Note: with "left" or "right" the track runs up/down, so the slide keys
# (A/D for P1) move the blaster up/down on screen.
SOLO_EDGE = "bottom"

# Targets: shared by all players; whoever hits one scores it
TARGET_COUNT = 4               # on screen at once with one player
TARGET_COUNT_PER_EXTRA_PLAYER = 2   # added for the second player (4 targets solo, 6 with two)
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
# Two players sit across from each other.
PLAYERS = [
    ("P1", (66, 133, 244), "circle", "bottom"),
    ("P2", (255, 152, 0), "square", "top"),
]
