# Photon Rush

One- or two-player laser game. Each player has a physical blaster (turn to aim, press to fire); both blasters plug into one LEGO SPIKE Prime hub running Pybricks. A PC reads the hub and runs the game on a monitor or projector. With two players, they sit side by side along the same edge. Players don't shoot each other: targets appear on screen and everyone races to score the most points before the timer runs out.

Made for **Tufts EN1 Simple Robotics** (instructor: Ethan Danahy) by a team including Isaac Melo
and Kerem Hosgor. The menu shows these credits (`CREDIT_COURSE` / `CREDIT_LINE` in `game/config.py`).

The keyboard stands in for the blasters, so the game can be played and tested without the hardware. `--input hub` switches to the physical blasters (see "Connecting the physical blasters").

## Run the game

```powershell
.\.venv\Scripts\python.exe -m game                          # starts on the menu with Solo selected
.\.venv\Scripts\python.exe -m game --players 2 --time 30    # starts on Double (2 players), 30 s round
.\.venv\Scripts\python.exe -m game --input hub              # play with the physical blasters
```

Use the `.venv` Python (3.14), which has the dependencies installed. Run it as a
module (`-m game`) from the project root; running `game/main.py` directly fails
because it uses package imports.

Setup if the venv is missing: `py -3.14 -m venv .venv`, then
`.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

| Key | Action |
|---|---|
| Left / Right (or Up / Down) | menu: change game mode |
| Enter | start / restart a round |
| Tab | results screen: back to the menu |
| P | pause / resume a round |
| R | during a round: restart it from the beginning right away (also while paused; not saved; `RESTART_KEY`) |
| V | admin: unlock / lock the laser size and bounce keys below (`ADMIN_KEY`). "ADMIN" shows beside the timer while unlocked. These keys are not shown on the menu |
| 1 / 2 (P1), 9 / 0 (P2) | admin only: shrink / grow that player's laser (`LASER_SIZE_KEYS`, starting width `LASER_WIDTHS`) |
| 3 / 4 (P1), 7 / 8 (P2) | admin only: fewer / more wall bounces for that player's laser on every shot; stacks with the ricochet power-up (`LASER_BOUNCE_KEYS`, starting values `LASER_BOUNCES`) |
| Backspace | end the round now and go to the results (also works while paused; `END_ROUND_KEY`). These scores are not saved to the leaderboard unless `LEADERBOARD_SAVE_ENDED = True` |
| L | menu: show / hide the leaderboard |
| A-Z, 0-9, Backspace, Enter | after a round: type your name for the leaderboard |
| M | mute |
| F5 | reload target settings from `game/config.py` |
| F11 | fullscreen |
| Esc | quit |

Player 1 (bottom, left): **A / D** aim, **S** fire.
Player 2 (bottom, right): **J / L** aim, **K** fire.

The slide (moving side to side) is switched off: `SLIDE = False` in `game/config.py`. Each
blaster stays at a fixed spot and only turns and fires (the physical blasters have no slide).
**Q / E** and **U / O** also aim. With `SLIDE = True` (keyboard only), A / D and J / L slide instead.

## What the game does

The start screen is a menu: pick a game mode (Solo or Double) with the arrow keys and press
Enter. After a round, Enter plays the same mode again and Tab goes back to the menu to change it.
Modes are listed in `MODES` in `game/config.py`.

- **Targets:** moving bullseye targets appear, drift around the arena, blink out if
  missed, and are replaced. Everyone shoots at the same pool; whoever hits a
  target scores its points. The most points when the timer ends wins.
- **Target types:** standard (red, 100 points), small and fast (yellow, 300 points) and big
  and slow (green, 100 points), mixed at random. The menu shows each type with its points.
  Types are defined in `TARGET_TYPES` in `game/config.py`: size, speed, lifetime, points,
  color and how often each appears. Add a line to add a type.
- **Ability targets (power-ups):** every few seconds (`ABILITY_SPAWN_EVERY`) a hexagon appears
  along the top of the arena and bounces around. Hitting it gives you its ability for a few
  seconds, shown on your score card with the time left and as an arc over your blaster that
  drains as it runs out:
  - **grow** (purple, a beam with outward arrows): your laser is wider for 8 s. It moves
    steadily.
  - **ricochet** (cyan): for 10 s each shot bounces off the walls up to 3 extra times
    (`RICOCHET_BOUNCES`, on top of the player's own `LASER_BOUNCES`), off all four walls, the
    bottom one included, so you can bank shots; the aim guide shows the bounced path. This one
    glitches, teleporting 80 px in a random direction every fraction of a second.

  Tune them in `ABILITY_TYPES` in `game/config.py` (F5 reloads them).
- **Leaderboard:** every player's result of every round is saved in `leaderboard.json`
  (not committed; it belongs to this computer), with points, targets hit, shots, accuracy,
  best streak and the date. Solo and Double are kept separately; the screen shows the top 10.
  After a round the results show on their own for 5 seconds (Enter skips the wait), then the
  leaderboard fades in and each player types a name of up to 10 letters or digits (`LEADERBOARD_NAME_LEN`) and presses Enter (Enter alone
  keeps P1 / P2). Results are saved the moment the round ends, so quitting early loses
  nothing. L on the menu shows the leaderboard any time. Delete `leaderboard.json` to reset
  it. Set in `LEADERBOARD*` in `game/config.py`.
- **Streak multiplier:** shots that hit in a row raise your multiplier (x2 after 3 hits,
  x3 after 6, up to x4), and each target scores its points times your multiplier. A shot
  that hits nothing resets it to x1, so aiming beats holding the trigger down. The score
  card shows your current multiplier; the results show each player's best streak.
  Set in `STREAK`, `STREAK_STEP` and `STREAK_MAX`.
- **Difficulty ramp:** new targets get smaller and faster as the round goes on (by the
  end: 0.6x size, 1.8x speed). Points stay the same. Set in `TARGET_RAMP*`.
- **Final rush:** in the last 30 seconds (`FINAL_RUSH_SECONDS`) only standard and small
  targets appear (`FINAL_RUSH_TYPES`), and they move 1.25x faster on top of the ramp
  (`FINAL_RUSH_SPEED`). Rounds last 1 minute 30 seconds (`ROUND_SECONDS`).
- **Changing targets while the game runs:** edit `TARGET_TYPES` or the ramp in
  `game/config.py`, save, and press **F5**. New targets use the new settings. If the file
  has a mistake, the game says so and keeps the old settings. From code:
  `game.set_target_type("small", points=500)`, `game.spawn_target("big")`, `game.set_ramp(...)`.
- **Arena:** the window is 900 high and its width matches your screen's shape
  (`ASPECT = "auto"` in `game/config.py`: 1440 x 900 on a 16:10 laptop, 1600 x 900 on a
  16:9 monitor), so fullscreen (F11) fills the screen with no black bars. Set `ASPECT` to a
  number such as `16 / 9` to fix the shape instead. If the window is bigger than the
  screen, it shrinks to fit (the picture is scaled, nothing is cut off), and you can drag it
  to any size. The arena spans the full width, with the timer above it and the score cards
  below, each card centred under its player's blaster.
- **Solo (default):** one shooter and seven targets. The game-over screen shows
  points, targets hit, shots and accuracy.
- **Double (`--players 2`):** both blasters on the bottom edge, side by side and
  equally spaced (one third and two thirds across). Each laser and aim guide is drawn in
  its player's colour so they are easy to tell apart. Ten targets are on screen instead of seven. Players can't hurt each
  other, and lasers pass through the other blaster. If two lasers hit the same target
  in the same frame, one player is picked at random. The results screen ranks both
  players; a tie on points goes to whoever needed fewer shots.
- **Aim limit and reachable targets:** blasters turn up to 87.5 degrees either side
  (`AIM_LIMIT`). Targets only appear and move where every player can aim at them, so a
  target low on the far side can never be out of reach.
- **Laser shades:** every shot is a different bright shade of the player's colour (warmer or
  cooler, vivid or pastel), so P1 always fires blue and P2 orange but rapid fire looks alive
  (`LASER_TINT`, 0 = every shot the same).
- **Lasers:** instant straight-line shots, 40 px wide (`LASER_WIDTHS`; the drawn beam is also
  the hitbox), with a 0.35 s fire cooldown (`FIRE_COOLDOWN`). They pierce: a shot goes on to
  the wall and pops every target on its line (`LASER_PIERCE`; `False` stops at the first
  target). A shot that pops several targets counts as one hit for accuracy and the streak.
- **Aim guide:** a dashed line from the muzzle to where the shot would land; the
  end ring turns white when it would hit.
- **Arena border:** a neon frame flowing from P1's blue on the left through violet and pink to
  P2's orange on the right, with a softly breathing glow and bright corners (`ARENA_BORDER_GLOW`).
- **In-arena score:** during a round each player's score floats in big numbers straight above
  their own blaster, near the top of the arena, so you never have to look down at the score
  strip. It sits behind the targets, lights up and counts up when it grows with a "+N" beside
  it, and shows the streak multiplier and the hits toward the next one (`HUD_SCORE`,
  `HUD_SCORE_Y`, `HUD_SCORE_ALPHA`).
- **Feedback:** a hit target is zapped out of existence over 1 s (`POP_SECONDS`): it flashes
  white, crackles with electric arcs and glitches (colour split, torn slices, flicker), then
  collapses into a line and a dot like an old screen switching off. Also hit bursts in the target's color, "+points" popups, screen shake and flashes. Sounds
  and music play automatically when their files are in `assets/`, and all of them are there:
  the laser shot (`sounds/shot.wav`, an original chiptune "pew"), the power-up sound (`sounds/power_up.ogg`), a glitchy glass crack when a ricochet target is hit
  (`sounds/ricochet_crack.wav`), rising jingles when a streak multiplier goes up (`sounds/streak_2.wav` to `streak_4.wav`), a
  falling "womp womp" when it is lost (`sounds/streak_lost.wav`), and
  little fanfares when a score passes 5,000, 10,000 and 20,000 (`SCORE_MILESTONES`,
  `sounds/milestone_5000.wav` and so on), which lean toward the player's side in Double
  (`SOUND_PAN`) and play louder than other sounds (`SOUND_BOOST`). Each comes with a big callout
  under that player's in-arena score (`HUD_CALLOUT_Y`, `HUD_CALLOUT_GAP`)
  ("HEATING UP!", "ON FIRE!", "UNSTOPPABLE!", "NICE!", "AWESOME!", "LEGENDARY!":
  `STREAK_CALLOUTS` / `MILESTONE_CALLOUTS`) that burns: flame-shaded, glowing letters with fire
  rising off them, more fire for a higher streak (`FIRE_TEXT`); soft pops for target hits (3 random versions per target type:
  `sounds/target_standard_1.wav` and so on; small is snappier, big is deeper), the menu music
  (`music/menu.mp3`), which loops on the start and results screens (after a round it starts
  15 s in, `RESULTS_MUSIC_START`), and the round music
  (`music/round.ogg`), which loops during a round. Each track fades out and the next fades in
  when a round starts or ends (`MUSIC_FADE_SECONDS` in `game/config.py`). A round starts with a
  "beep, beep, BEEP!" (`sounds/countdown.wav`) and ends with a game over jingle
  (`sounds/round_end.wav`); all file names are in `assets/README.md`.
- **Visual feedback** (drawing only; each part can be switched off in `game/config.py`):
  - *Blasters:* an arc over each blaster is full when it can fire, empties on a shot and
    refills over the cooldown, so a press during the cooldown never looks like a broken
    trigger. Further out, one arc per active power-up in its colour drains as it runs out and
    blinks for its last 2 seconds. A blaster kicks back and flashes when it fires, and glows
    hotter with each streak multiplier (`BLASTER_GAUGES`, `BLASTER_RECOIL`, `BLASTER_HEAT`).
  - *Lasers* fade by narrowing to a bright thread; wide (grow) beams get a soft glowing edge.
    While fully lit a beam is exactly as wide as what it hits.
  - *Targets* glow softly, ripple when they appear and carry a thin ring that runs down with
    their time left (`TARGET_GLOW`, `TARGET_TIMERS`, `TARGET_RIPPLE`). Hit numbers are
    outlined, grow with the points and show the multiplier ("+300" / "x3"); a new streak
    callout replaces the old one, so "x3 lost" never covers "ON FIRE!".
  - *Round:* a big "GO!" at the start; "FINAL RUSH!" when the final rush begins, with a
    white-hot pulsing border and an orange timer; the last 10 seconds count down in big
    numbers behind the targets; a bar under the timer shows the time left (`ROUND_BANNERS`,
    `COUNTDOWN_SECONDS`, `TIMER_BAR`).
  - *Double:* a gold crown over the leader's score pops when the lead changes (`LEAD_CROWN`).
  - *Results:* confetti in the winner's colour, scores counting up and a crown by the winner
    (`CONFETTI`).
  - *Physical blasters:* each score card has a link dot (green connected, yellow waiting,
    blinking red lost), a blaster whose link drops shows "BLASTER: reconnecting" (or "no
    signal") above it, and the menu says whether each blaster is connected yet.

## Settings

Everything tunable is in [`game/config.py`](game/config.py): round length (90 seconds,
`ROUND_SECONDS`), fire cooldown, laser width, piercing and bounces, beam duration, aim limit,
target count, target types, power-ups, difficulty ramp and final rush, streaks, the
leaderboard, the solo shooter's edge (`SOLO_EDGE`), aim guide, volumes, effects, the visual
feedback switches, and the hub and aim smoothing settings. F5 reloads the target, power-up,
ramp and final rush settings while the game runs (`RELOADABLE` in `game/main.py`).

## Layout

| Folder | Purpose |
|---|---|
| `game/` | `model.py` rules (no drawing), `render.py`, `audio.py`, `effects.py`, `hud.py` (where each in-arena score goes), `leaderboard.py`, `assets.py`, `config.py`, `main.py` |
| `input/` | `controller.py` (the `Controller` interface and the keyboard) and `hub_controller.py` (the physical blasters) |
| `hub/` | Pybricks programs that run on the hub: `blaster_hub.py` (the game's), `latency_probe.py` (for the latency tool) and `latency_hub.py` (the old broadcast test) |
| `tools/` | Calibration and live monitor (`calibrate_blaster.py`); latency tools (`blaster_latency.py`, and `latency_test.py` from the broadcast test) |
| `assets/` | Sound effects, music, fonts, images (file names listed in `assets/README.md`; credits in `assets/CREDITS.md`) |
| `docs/` | Notes and documents (empty so far) |

## How the pieces fit

Each frame, `game/main.py` asks every controller for a `ControllerState`
(`slide` 0-1 along the track, unused while the slide is off; `aim` in degrees; `fire`),
passes them to `Game.update()` in `model.py`, then draws with `render.py`. The simulation
emits events (shots, hits, streaks, milestones, power-ups, round start and end) that `audio.py` and
`effects.py` react to, so the rules contain no sound or drawing code.

## How the blasters plug in

The game only ever sees `ControllerState`, so physical blasters are just another
controller; `model.py`, `audio.py` and `effects.py` don't know about them. The only extra is
each blaster's link status, which `main.py` passes to `render.py` for the link dots and warnings.

- `input/hub_controller.py`: `HubLink` keeps the hub connected in a background
  thread (so the game loop never waits on Bluetooth) and remembers its latest
  reading of both blasters. Each player has a `HubController` for one blaster
  (`left` or `right`), and both share the one `HubLink`. It converts its blaster's
  values with that blaster's `Calibration`: turn motor angle -> `aim` (degrees,
  positive = clockwise), force above a threshold -> `fire`.
- `hub/blaster_hub.py`: the program on the hub, which prints
  `left_turn left_force right_turn right_force` lines.
- `tools/calibrate_blaster.py`: calibration and a live monitor.
- `game/main.py`: `--input keyboard|hub` picks the controllers.

Overtravel: a blaster can be turned past the aim limit.
Plainly clamping there would leave the display stuck until you moved all the way back (a
"dead zone", or windup). Instead the controller learns how far each end really reaches
(up to `OVERTRAVEL_ALLOWANCE` in `game/config.py`) and uses that as the limit, so moving back
responds immediately. The middle of each axis stays exactly 1:1, and what it learned is
forgotten whenever the hub reconnects. Set the allowance to 0 to turn it off.

Differences from the keyboard: blasters report absolute positions (the keyboard
moves at a fixed speed), and the force sensor needs a threshold.

## Connecting the physical blasters

Both blasters plug into **one** SPIKE Prime hub. The blasters only turn and fire; there
is no slide.

1. **Pybricks firmware on the hub.** Open [code.pybricks.com](https://code.pybricks.com)
   in Chrome or Edge, connect the hub by USB and follow "Install Pybricks firmware".
   (This replaces the stock LEGO firmware; the LEGO app can restore it.)
2. **Wiring** (change it in the `PORTS` table at the top of `hub/blaster_hub.py`):

   | Blaster | Player | Turn motor | Force sensor |
   |---|---|---|---|
   | Left | P1 | **A** | **E** |
   | Right | P2 | **B** | **F** |

3. **Hub name:** set `HUB_NAME` in `game/config.py` to the hub's Bluetooth name (a new
   hub is called "Pybricks Hub"; rename it in Pybricks Code). `HUB_BLASTERS` says which
   blaster each player uses (`["left", "right"]`; in Solo, P1 uses the left one).
4. **Close Pybricks Code** (or disconnect it). A hub can only talk to one app at once.
5. **Start pose:** the hub zeroes its angles when the program starts, so aim both
   blasters straight ahead before starting.
6. **Check the link:** `.\.venv\Scripts\python.exe tools\calibrate_blaster.py --monitor`
   shows both blasters' raw readings, the mapped aim and fire, and the readings per second.
   **Measure the delay:** `.\.venv\Scripts\python.exe tools\blaster_latency.py` (game closed)
   runs a timestamped copy of the hub program for 20 s and reports readings/s, the ping round
   trip, and the backlog (how far readings fall behind) with the blasters still and turning.
   Try other hub settings with `--wait 20` or `--deadband 1` and compare.
   The game smooths each blaster's aim (`AIM_SMOOTHING` in config): steady when held still,
   quick on fast turns. Lower `AIM_SMOOTH_MIN_CUTOFF` for steadier aim, raise `AIM_SMOOTH_BETA`
   for snappier fast turns, or set `AIM_SMOOTHING = False` for raw aim.
7. **Calibrate:** `.\.venv\Scripts\python.exe tools\calibrate_blaster.py` walks through
   turn direction and fire threshold for the left blaster, then the right one, and saves
   them in `calibration.json` as `"<hub name> left"` and `"<hub name> right"` (not
   committed; it belongs to your hardware). `--blaster left` or `--blaster right` redoes
   just one.
8. **Play:** `.\.venv\Scripts\python.exe -m game --input hub`

The game downloads and starts `hub/blaster_hub.py` itself and stops it when you quit.
If the hub drops out the game holds the blasters' last positions, stops them firing, and
keeps trying to reconnect. If one blaster is unplugged, the hub reports it as not turned
and not pressed, so the other can be tested on its own. Players without an entry in
`HUB_BLASTERS` use the keyboard.

The game has been played on the real hub with this program; the aim smoothing and the
latency tool came out of that. To check a setup, watch the readings per second in the
monitor while turning (an idle blaster only sends a 5/s heartbeat) or run
`tools/blaster_latency.py`. If readings stay well under ~50/s, aiming will feel laggy and
USB is worth trying.

## Stack

- Hub: Pybricks firmware (MicroPython)
- PC: Python 3.14 (venv), pygame-ce, bleak, pyserial, pybricksdev
- Transport: a normal Bluetooth connection to the hub (pybricksdev), which streams
  readings and can later carry feedback back to the hub. The Pybricks BLE broadcast
  option advertises only about every 100 ms (~10 updates/s), so it was not used.
  USB remains a fallback if the connected link proves too slow.

## Milestones

Done:
- [x] Game: arena, Solo and Double target races, timer and scoring (playable on the keyboard)
- [x] Scoring: target types, streak multiplier, power-ups, difficulty ramp, final rush and leaderboard
- [x] Feedback: aim guide, sounds and music, effects, in-arena score and the visual feedback above
- [x] Blasters: both on one hub over Bluetooth, calibration tool, live monitor, latency tool and
  aim smoothing; played on the real hub
- [x] Final polish: admin controls, restart key and the visual feedback pass

What could come next is under "Future ideas".

## Future ideas

Gameplay
- Extra game modes (team play, survival, timed challenges)
- More power-ups such as rapid fire or a shield (grow and ricochet are in, and lasers
  already pierce)
- Blast radius around the impact point (considered and set aside for now)
- Difficulty levels (easy / normal / hard)

Blaster and hardware
- Two-way communication so the game can flash hub lights, beep or buzz a motor on a hit
- USB connection if Bluetooth turns out to be too slow
- A battery indicator for the hub (the on-screen link warning is in)
- Home the blaster automatically on startup instead of requiring a home pose
- One press, one shot (instead of repeat-fire while held) as a calibration option

Display
- Table or projector mode with each player's score and text facing their own edge
- A logo and a custom font (`assets/fonts/` and `assets/images/` are reserved for them)

Project
- Automated tests in a `tests/` folder (the checks so far were run ad hoc)
- A `run.py` launcher so the game starts from VS Code's play button
