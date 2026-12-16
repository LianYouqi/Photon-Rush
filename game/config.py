"""Tunable constants. Distances are in logical pixels."""

# Window. Its height is fixed and its width is WINDOW_H x ASPECT:
#   "auto"  match the shape of the screen the game opens on, so it fills it with no black bars
#           (1440 x 900 on a 16:10 laptop, 1600 x 900 on a 16:9 projector)
#   16/9 or 16/10 (or any number)  the same shape on every screen
# Either way the window is shrunk to fit if the screen is too small, and F11 goes fullscreen.
# The arena spans the full width, between a strip at the top for the title and timer and a
# strip at the bottom for the score cards.
ASPECT = "auto"
ASPECT_FALLBACK = 16 / 10      # used if the screen size cannot be read
WINDOW_H = 900
WINDOW_W = round(WINDOW_H * ASPECT_FALLBACK)   # replaced at startup from ASPECT (game/main.py)
HEADER_H = 70                  # strip above the arena
FOOTER_H = 100                 # strip below the arena (score cards)
ARENA_X, ARENA_Y = 0, HEADER_H                 # top-left of the arena in the window
ARENA_W = WINDOW_W                             # full width (also replaced at startup)
ARENA_H = WINDOW_H - HEADER_H - FOOTER_H       # 730

# Game modes shown on the menu: (name, number of players, one-line description).
# Add a line here to add a menu entry; the number of players must not exceed len(PLAYERS).
MODES = [
    ("Solo", 1, "Hit as many targets as you can before time runs out"),
    ("Double", 2, "Two blasters side by side race for the same targets"),
]

# Credits shown on the menu: the course above the title and one line under it ("" hides either).
CREDIT_COURSE = "Tufts EN1 Simple Robotics"
CREDIT_LINE = "Instructor: Ethan Danahy      Created by Youqi Lian, Isaac Melo, and Kerem Hosgor"

# Rules
ROUND_SECONDS = 90              # 1 minute 30 seconds
FIRE_COOLDOWN = 0.35
BEAM_SECONDS = 0.22            # how long a laser stays on screen (drawing only; hits are instant)
BEAM_GROW_SECONDS = 0.04       # the beam shoots out from the muzzle over this time, then fades
BEAM_SHIMMER = 0.35            # how much the beam's width and brightness flicker (0 = steady)
WALL_SPARKS = 10               # sparks where a laser hits the arena's edge (0 = none)
WALL_SPARK_SIZE = 1.0          # size of those sparks and the impact flash for a 6 px laser (1.0 = normal)
WALL_SPARK_GROWTH = 0.5        # how much wider lasers make bigger sparks: 0 = same for every width,
                               # 0.5 = 4x the width gives 2x the sparks, 1 = in step with the width

# Streak multiplier: shots that hit in a row raise your multiplier, and every target
# you hit scores its points x your multiplier. A shot that hits nothing resets it to x1,
# so careful aim beats holding the trigger down.
# With STREAK_STEP = 3: hits 1-2 score x1, hits 3-5 x2, hits 6-8 x3, and so on.
STREAK = True                  # False = no multiplier, every target scores its plain points
STREAK_STEP = 3                # hits in a row needed for each +1 to the multiplier
STREAK_MAX = 4                 # the multiplier never goes above this
SCORE_MILESTONES = [5000, 10000, 20000]   # a jingle and a popup when a player's score passes each
# Big callout words shown with each streak level and milestone (a missing one shows plain text)
STREAK_CALLOUTS = {2: "HEATING UP!", 3: "ON FIRE!", 4: "UNSTOPPABLE!"}
MILESTONE_CALLOUTS = {5000: "NICE!", 10000: "AWESOME!", 20000: "LEGENDARY!"}
FIRE_TEXT = True               # the callouts burn: flame-coloured, glowing text with fire rising off it

# In-arena HUD: each player's score floats in a column straight above their own blaster, near
# the top of the arena, so nobody has to look down at the score strip while playing. It sits
# behind the targets, lights up and counts up when it grows, and shows the streak under it.
# Positions are fractions of the arena's height, from the top.
HUD_SCORE = True
HUD_SCORE_Y = 0.13
HUD_SCORE_ALPHA = 0.45         # how solid the score is between hits (1 = fully solid)
HUD_CALLOUT_Y = 0.36           # streak callouts ("ON FIRE!") and "x3 lost" appear here, under the score
HUD_CALLOUT_GAP = 0.14         # milestone callouts ("AWESOME!") one row further down

# Laser size: the beam's width in px. What you see is the hitbox, so a wider laser
# also hits targets it only passes near. Each player has their own size.
LASER_WIDTHS = [40, 40]        # starting width for P1, P2
LASER_WIDTH_MIN = 2
LASER_WIDTH_MAX = 100
LASER_WIDTH_STEP = 4           # change per key press
LASER_SIZE_KEYS = True         # admin (ADMIN_KEY first): 1 / 2 shrink / grow P1's laser, 9 / 0 shrink / grow P2's

# Piercing: a piercing laser goes through targets to the wall and pops EVERY target
# its beam touches (wider beam = more targets). Off: it stops at the first target.
# Per player, like the width.
LASER_PIERCE = [True, True]    # P1, P2

# Bounces: each player's laser bounces off the walls this many times on EVERY shot, even
# without the ricochet power-up. Picking up ricochet adds RICOCHET_BOUNCES on top (they stack).
LASER_BOUNCES = [0, 0]         # P1, P2
LASER_BOUNCES_MAX = 50
LASER_BOUNCE_KEYS = True       # admin (ADMIN_KEY first): 3 / 4 fewer / more bounces for P1, 7 / 8 for P2

# Laser color per player: None = the player's own color (blue for P1, orange for P2),
# or an (R, G, B) tuple with each value 0-255, e.g. (0, 255, 120) for green.
# Only the beam and its aim guide change; the blaster and score card keep the player's color.
LASER_COLORS = [None, None]    # P1, P2: each laser in its player's colour, so side-by-side aim guides are easy to tell apart
# Every shot is a different bright shade of that colour (warmer or cooler, vivid or pastel),
# so a burst of fire looks alive but P1 stays blue and P2 orange. 0 = every shot identical,
# 1 = normal, higher = even more varied.
LASER_TINT = 1.0

# Blasters
# Slide: True = each blaster moves side to side along its edge. False = it stays at a fixed
# spot and only turns and fires; the keyboard's slide keys (A / D for P1, J / L for P2) then
# turn the blaster instead, and the calibration tool skips the slide step.
SLIDE = False
BODY_RADIUS = 22
AIM_LIMIT = 87.5                 # degrees either side of straight-inward
EDGE_MARGIN = 40               # keeps blasters off the arena corners

# Leaderboard: every player's result of every round is saved in leaderboard.json (not
# committed: it belongs to this computer), per game mode. After a round the results show on
# their own for LEADERBOARD_DELAY seconds, then the leaderboard fades in and each player types
# a name. L on the menu shows it.
END_ROUND_KEY = "backspace"    # ends the round early and goes to the results (a pygame key name)
LEADERBOARD_SAVE_ENDED = False # True = rounds ended early with END_ROUND_KEY are saved to the leaderboard too
RESTART_KEY = "r"              # during a round: start it again from the beginning right away (not saved)
# Admin controls: the laser size and bounce keys (LASER_SIZE_KEYS / LASER_BOUNCE_KEYS) do
# nothing, and are not shown on the menu, until ADMIN_KEY is pressed. Press it again to lock them.
ADMIN_KEY = "v"
LEADERBOARD = True
LEADERBOARD_SIZE = 10          # scores shown per mode (all of them are saved)
LEADERBOARD_DELAY = 5.0        # seconds after a round before the leaderboard appears
LEADERBOARD_FADE = 0.8         # seconds it takes to fade in
LEADERBOARD_NAME_LEN = 10      # most letters / digits in a name (3 = arcade-style initials)

# Audio (files go in assets/sounds and assets/music, see assets/README.md)
SFX_VOLUME = 0.8               # 0.0 - 1.0
MUSIC_VOLUME = 0.5             # 0.0 - 1.0
# Per-sound volume: SFX_VOLUME is multiplied by these for sounds whose names start with them
# (above 1 = louder, below 1 = quieter; the result is capped at full volume, 1.0).
# Target pops are raised and the shot lowered, so a hit is not hidden by the shot fired with it.
SOUND_BOOST = {"streak": 1.3, "milestone": 1.3, "target": 1.25, "shot": 0.6}
SOUND_PAN = 0.7                # streak / milestone sounds lean toward the player's side in Double
                               # (0 = centred, 1 = fully left / right). Solo stays centred.
RESULTS_MUSIC_START = 15.0     # the menu music starts this many seconds in on the results screen
MUSIC_FADE_SECONDS = 1.5       # music fades out when a round starts and fades back in when it ends (0 = cut)

# Arena border: a neon frame flowing from P1's colour (left) through violet and pink to P2's
# (right), with a soft glow that slowly breathes. False = a plain grey line.
ARENA_BORDER_GLOW = True

# Visual feedback
EFFECTS = True                 # particles, popups, screen shake, flashes
SHAKE_SHOT = 10                # screen shake strength (px) when firing
SHAKE_HIT = 5                  # ... when a target is hit
SHAKE_DECAY = 30               # how fast shake dies down (px/s)

# Blaster feedback (drawing only: the rules never see these)
BLASTER_GAUGES = True          # above each blaster: a charge arc (full = ready to fire; it empties on a
                               # shot and refills over FIRE_COOLDOWN) and, further out, one arc per
                               # active power-up in its colour, draining as it runs out
BLASTER_RECOIL = 6             # px a blaster kicks back when it fires (0 = none)
BLASTER_HEAT = True            # a blaster glows hotter as its streak multiplier climbs
TARGET_GLOW = True             # a soft glow around each target, so it stands out from the grid
TARGET_TIMERS = True           # a thin ring around each target that runs down with its time left
TARGET_RIPPLE = True           # a ripple where a new target appears

# Round feedback (drawing only)
ROUND_BANNERS = True           # a big "GO!" when a round starts and "FINAL RUSH!" when the final rush
                               # begins (the border then pulses white-hot and the timer turns orange)
COUNTDOWN_SECONDS = 10         # the last seconds count down in big numbers behind the targets (0 = off)
TIMER_BAR = True               # a bar under the timer showing how much of the round is left
LEAD_CROWN = True              # with 2+ players: a crown over the leader's score that pops when the lead changes
CONFETTI = True                # confetti in the winner's colour on the results screen

# Aim guide: dashed line showing where the laser will go
AIM_GUIDE = True               # set False to hide it
AIM_DASH = 14                  # length of each dash
AIM_GAP = 10                   # space between dashes
AIM_GUIDE_SPEED = 70           # px/s the dashes march toward the target; 0 = still

# Which edge the shooter sits on when playing alone: "top", "bottom", "left" or "right".
# (With two players, each uses the edge listed in PLAYERS below: both bottom.)
# Note: with "left" or "right" the track runs up/down, so the slide keys
# (A/D for P1) move the blaster up/down on screen.
SOLO_EDGE = "bottom"

# Targets: shared by all players; whoever hits one scores it
TARGET_COUNT = 7               # on screen at once with one player (the wide arena is about twice the old area)
TARGET_COUNT_PER_EXTRA_PLAYER = 3   # added for the second player (7 targets solo, 10 with two)
TARGET_MARGIN = 80             # targets stay this far inside the arena edges
TARGET_SPAWN_DELAY = 0.35      # pause before a replacement appears

# Target types. Each new target picks one at random. Add a line to add a type.
#   weight  how often it appears compared with the others (6 vs 2 = three times as often; 0 = never)
#   radius  size in px; this is also its hitbox (at most TARGET_MARGIN)
#   speed   (min, max) px/s; each target gets a random speed in this range
#   life    (min, max) seconds before an unhit target vanishes
#   points  score for hitting it; keep these multiples of 100 so every score is too
#   color   (R, G, B) of its rings, each value 0-255
# While the game runs: press F5 to reload these (and the ramp below) from this file,
# or call Game.set_target_type(...) from code. Changes apply to targets that appear afterwards.
TARGET_TYPES = {
    "standard": dict(weight=6, radius=24, speed=(30, 80),   life=(5.0, 8.0),  points=100, color=(235, 64, 52)),
    "small":    dict(weight=2, radius=14, speed=(110, 190), life=(3.5, 5.0),  points=300, color=(255, 196, 0)),
    "big":      dict(weight=2, radius=40, speed=(15, 35),   life=(7.0, 10.0), points=100, color=(70, 190, 120)),
}

# Ability targets (power-ups). They are not in TARGET_TYPES: they have their own timer and do
# not count toward TARGET_COUNT. Each appears somewhere along the TOP of the arena, bounces
# around like a target, and glitches: every glitch_every seconds it teleports glitch_distance
# px in a random direction. Hitting one gives the shooter its ability for `duration` seconds
# (hitting another of the same kind restarts the time). They score no points by default.
#   grow      the laser is GROW_WIDTH_BONUS px wider
#   ricochet  the laser bounces off the walls, up to RICOCHET_BOUNCES times per shot
# The settings are the same as TARGET_TYPES (weight picks between the abilities), plus
# glitch_every (min, max) seconds, glitch_distance px (0 = it never glitches, just bounces) and
# duration seconds. F5 reloads these too.
ABILITIES = True
ABILITY_SPAWN_EVERY = (5.0, 10.0)  # seconds between ability targets (random in this range)
ABILITY_MAX_ON_SCREEN = 2
ABILITY_TYPES = {
    "grow":     dict(weight=1, radius=22, speed=(70, 120), life=(6.0, 9.0), points=0, color=(170, 90, 255),
                     glitch_every=(0.4, 1.0), glitch_distance=0, duration=8.0),   # 0 = no glitching
    "ricochet": dict(weight=1, radius=22, speed=(70, 120), life=(6.0, 9.0), points=0, color=(0, 215, 215),
                     glitch_every=(0.1, 0.3), glitch_distance=80, duration=10.0),
}
GROW_WIDTH_BONUS = 60              # px added to the laser while "grow" is active
RICOCHET_BOUNCES = 2               # extra wall bounces per shot while "ricochet" is active, added to the
                                   # player's own LASER_BOUNCES (0 = none),
                                   # off every wall, the blasters' own bottom wall included.

# Difficulty ramp: new targets get smaller and faster as the round goes on, reaching
# these multipliers when the timer hits zero (1.0 = no change). Points don't change.
TARGET_RAMP = True
TARGET_RAMP_SIZE = 0.6         # x size at the end of the round
TARGET_RAMP_SPEED = 1.8        # x speed at the end of the round
TARGET_MIN_RADIUS = 8          # the ramp never shrinks a target below this

# Final rush: in the last FINAL_RUSH_SECONDS of a round, only the FINAL_RUSH_TYPES can appear,
# and new targets move FINAL_RUSH_SPEED times faster on top of the ramp. Targets already on
# screen are left alone. FINAL_RUSH_SECONDS = 0 turns it off. F5 reloads these too.
FINAL_RUSH_SECONDS = 30
FINAL_RUSH_TYPES = ["standard", "small"]
FINAL_RUSH_SPEED = 1.25
POP_SECONDS = 1.0              # seconds a hit target takes to be zapped out of existence (flash,
                               # electric arcs and glitching, then it collapses into a line and a dot)

# Physical blasters (used with: python -m game --input hub)
# Both blasters plug into ONE hub (ports are in hub/blaster_hub.py). HUB_NAME is that hub's
# Bluetooth name (set in Pybricks Code; a new hub is called "Pybricks Hub").
HUB_NAME = "Panda"
# Which blaster each player uses, in player order: P1 the left one, P2 the right one.
# In Solo, P1 uses the first entry. Players with no entry here use the keyboard.
HUB_BLASTERS = ["left", "right"]

# Overtravel: a blaster can be pushed past the end of its slide or turned past the aim limit.
# Without this, the game stays stuck at the limit until you move all the way back to where the
# blaster "should" have stopped. With it, the game learns how far each end really reaches and
# treats that as the limit, so moving back responds at once. This is how far past the calibrated
# range it will learn, as a fraction of half the range (0.5 = up to 50% more); 0 turns it off.
# It starts fresh each time a hub connects.
OVERTRAVEL_ALLOWANCE = 0.5

# Aim smoothing for the physical blasters (keyboard aim is not affected). The hub's angle comes
# in whole degrees, wobbles a little at rest and arrives in bursts, so raw aim twitches. This
# smooths it heavily when a blaster is still or turning slowly, and less the faster it turns.
AIM_SMOOTHING = True
AIM_SMOOTH_MIN_CUTOFF = 1.5    # lower = steadier when still, but slow turns trail a little more
AIM_SMOOTH_BETA = 0.08         # higher = less trailing on fast turns, a bit less smoothing

# Player look and placement: (name, color, shape, edge of the arena)
# Players on the same edge are spaced equally along it (two on the bottom: one third and
# two thirds across). Targets stay where every player can aim at them (see AIM_LIMIT).
PLAYERS = [
    ("P1", (66, 133, 244), "circle", "bottom"),
    ("P2", (255, 152, 0), "square", "bottom"),
]
