# Tabletop Laser Arena

Four-player laser game. Each player has a physical blaster (slide, turn, press) built on a LEGO SPIKE Prime hub running Pybricks. A PC reads all four hubs and runs the game on a monitor or projector.

Right now the game runs with one shooter and keyboard controls, so it can be built and tested without the hardware. The keyboard is a stand-in: each blaster's real inputs will replace it later (see "Replacing the keyboard with the blasters").

## Run the game

```powershell
.\.venv\Scripts\python.exe -m game                          # one shooter + moving targets, 90 s round
.\.venv\Scripts\python.exe -m game --players 2 --time 30    # head-to-head (2-4 players)
```

Use the `.venv` Python (3.14), which has the dependencies installed. Run it as a
module (`-m game`) from the project root; running `game/main.py` directly fails
because it uses package imports.

Setup if the venv is missing: `py -3.14 -m venv .venv`, then
`.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

| Key | Action |
|---|---|
| Enter | start / restart a round |
| M | mute |
| F11 | fullscreen |
| Esc | quit |

Solo shooter (bottom edge): **A / D** slide, **Q / E** aim, **S** fire. Keys for
players 2-4 are listed on the start screen.

## What the game does

- **Solo target practice (default):** four moving bullseye targets appear, drift,
  blink out if missed, and are replaced. Score is targets hit; the game-over
  screen shows shots and accuracy.
- **Head-to-head (`--players 2-4`):** blasters on the four edges, eliminations,
  respawn after 1.5 s with spawn protection, ranking at the end. Built and
  tested, but off by default until the other blasters exist.
- **Lasers:** instant straight-line shots with a fire cooldown. They hit the
  first target or player on the line.
- **Aim guide:** a dashed line from the muzzle to where the shot would land; the
  end ring turns white when it would hit.
- **Feedback:** hit bursts, "+1" popups, screen shake and flashes. Sound effects
  and music are wired in and play automatically once files are added to `assets/`.

## Settings

Everything tunable is in [`game/config.py`](game/config.py): round length,
respawn time, fire cooldown, beam duration, aim limit, target count/size/speed,
the solo shooter's edge (`SOLO_EDGE`), aim guide, volumes and effects.

## Layout

| Folder | Purpose |
|---|---|
| `game/` | `model.py` rules (no drawing), `render.py`, `audio.py`, `effects.py`, `assets.py`, `config.py`, `main.py` |
| `input/` | `Controller` interface and the keyboard controller; hub controllers will go here |
| `hub/` | Pybricks programs that run on the hubs (currently the latency-test program) |
| `tools/` | Latency test and calibration utilities |
| `assets/` | Sound effects, music, fonts, images (file names listed in `assets/README.md`; credits in `assets/CREDITS.md`) |
| `docs/` | Proposal, notes, latency results |

## How the pieces fit

Each frame, `game/main.py` asks every controller for a `ControllerState`
(`slide` 0-1 along the track, `aim` in degrees, `fire`), passes them to
`Game.update()` in `model.py`, then draws with `render.py`. The simulation emits
events (shot, kill, target, respawn, round start/end) that `audio.py` and
`effects.py` react to, so the rules contain no sound or drawing code.

## Replacing the keyboard with the blasters

The game only ever sees `ControllerState`, so physical blasters plug in as
another controller without touching `model.py`, `render.py`, `audio.py` or
`effects.py`. The work is:

1. A `HubController` in `input/` that reads one hub's latest values in a
   background thread (so the game loop never waits on Bluetooth/USB).
2. Mapping hub readings to game values: slide motor angle -> `slide` (0-1),
   turn motor angle -> `aim` (degrees, 0 = straight inward, positive =
   clockwise), force sensor above a threshold -> `fire`.
3. A one-time calibration (track ends, straight-ahead) stored in the config.
4. A way to pick the input in `main.py` (for example `--input keyboard|hub`),
   matching each hub to a player by channel or name.
5. The hub program: `hub/latency_hub.py` is the starting point.

Differences from the keyboard: blasters report absolute positions (the keyboard
moves at a fixed speed), the force sensor needs a threshold and debouncing, and
a dropped hub should hold its last position or show a warning.

## Stack

- Hubs: Pybricks firmware (MicroPython)
- PC: Python 3.14 (venv), pygame-ce, bleak, pyserial, pybricksdev
- Transport: undecided. Pybricks BLE broadcast advertises about every 100 ms
  (~10 updates/s), which is likely too slow for aiming; USB serial or a
  connected BLE link is the likely choice. The latency test would settle it.

## Status

Done:
- On-screen game with keyboard control: arena, hitscan lasers, solo target
  practice, head-to-head mode, timer, scoreboard, aim guide
- Visual effects; audio and music support (silent until asset files are added)
- Asset folder layout and loader that tolerates missing files

Written but never run on hardware:
- `hub/latency_hub.py` and `tools/latency_test.py` (BLE broadcast latency test)

Not done:
- Latency test results (skipped for now); the riskiest assumption in the
  proposal, four hubs at once with low delay, is still untested
- Hub-backed controller and calibration
- Physical blasters and tracks; players 2-4 in hardware
- Sound and music files
- Feedback on the blasters themselves (hub lights/beeps need a two-way link)
- Automated tests in the repo (checks so far were run ad hoc)

## Plan

1. Latency test (1 hub, then 4 hubs) - skipped for now
2. Input layer: `Controller` interface and keyboard controller (done); hub controller (next, needs hardware)
3. Game core: arena, movement, aim, hitscan, eliminations, respawn, timer (done)
4. One-blaster prototype with targets (on screen done; physical blaster pending)
5. Build blasters 2-4 and integrate
6. Visual effects, audio, feedback (effects done; sound files and blaster feedback pending)
