# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A one- or two-player tabletop laser game. Each player has a physical blaster (slide along a track, turn to aim, press to fire) built on a LEGO SPIKE Prime hub running Pybricks firmware. A PC runs the game in pygame-ce and reads the hubs over Bluetooth. Players race to hit shared on-screen targets; they never shoot each other. The keyboard stands in for the blasters so everything can be developed without the hardware. README.md has the full user-facing details (controls, hardware setup, milestones).

## Commands

Windows, PowerShell. Always use the venv Python (3.14) and run from the project root.

```powershell
.\.venv\Scripts\python.exe -m game                                # menu, keyboard input
.\.venv\Scripts\python.exe -m game --players 2 --time 30          # start on Double (2 players), 30 s rounds
.\.venv\Scripts\python.exe -m game --input hub                    # physical blasters (HUB_NAMES in config)
.\.venv\Scripts\python.exe tools\calibrate_blaster.py --monitor   # live hub readings + readings/s
.\.venv\Scripts\python.exe tools\calibrate_blaster.py [--name "<hub>"]   # writes calibration.json
.\.venv\Scripts\python.exe tools\latency_test.py --selftest
```

- Run the game as a module (`-m game`). `python game/main.py` fails because of package imports.
- Recreate the venv: `py -3.14 -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
- There is no test suite or linter yet. Checks have been ad hoc scripts. `game/model.py` imports no pygame and `Game` takes a `seed`, so rules can be tested headless. `HubLink` takes injectable `connect` / `is_connected` functions, so the hub link can be tested with a fake hub. To smoke-test rendering without a window, set `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy`.

## Architecture

**Frame loop** (`game/main.py`, `App.frame`): poll each controller for a `ControllerState` â†’ `Game.update(dt, states)` â†’ `AudioManager` and `Effects` consume `game.events` â†’ events are cleared â†’ `Renderer.draw`.

**Strict separation, keep it that way:**
- `game/model.py` holds all the rules and no pygame, drawing or sound. It communicates outward only by appending tuples to `game.events` (`("shot", idx)`, `("target", idx, x, y)`, `("round_start",)`, `("round_end",)`). Audio and effects react to those events, and `main.py` drains them each frame.
- The game only ever sees `ControllerState(slide 0â€“1, aim degrees, fire bool)` from `input/controller.py`. `KeyboardController` and `HubController` are interchangeable; hardware changes must not touch `game/`.

**Arena size:** the window is `WINDOW_W` x `WINDOW_H` (900 high) and the arena is `ARENA_W` x `ARENA_H` (full width x 730), between a header strip (`HEADER_H`) and a footer strip for the score cards (`FOOTER_H`). The width is not fixed: `apply_aspect()` in `main.py` sets `C.WINDOW_W` and `C.ARENA_W` at startup from `config.ASPECT` (`"auto"` = the desktop's shape, or a number; clamped to `ASPECT_RANGE`, `ASPECT_FALLBACK` if unreadable). So always read them as `C.ARENA_W` at run time, never `from .config import ARENA_W`. It is not square: always use `ARENA_W` for x and `ARENA_H` for y, and `edge_length(edge)` for how long an edge is. The window is `SCALED | RESIZABLE`; `fit_window()` shrinks it to fit the screen. pygame's SCALED mode sets the window's minimum size to the logical size, which silently blocks resizing, so `fit_window` lowers `minimum_size` first. Windows display scaling (e.g. 125%) means pygame sees the logical desktop (1536 x 960 on a 1920 x 1200 laptop).

**Game model conventions:** coordinates are arena-local ((0, 0) at the arena's top-left, y down). Angles are degrees, positive = clockwise on screen. `aim` is relative to straight inward from the player's edge (`INWARD` in model.py). Phases go `ready` (menu) â†’ `playing` â†’ `over`. All shots in a frame are traced first and then resolved together; a target hit by several players in one frame goes to a random one of them.

**Laser properties are per player:** width (the drawn beam is also the hitbox), piercing (goes to the wall and pops every target it touches, otherwise it stops at the first target) and colour (`None` means the player's own colour). Each is stored on `Player`, set from the `LASER_*` lists in config when a round starts, and changed through `Game.set_laser_width` / `change_laser_width` / `set_pierce` / `set_laser_color`. A piercing shot that pops several targets still counts as one hit shot for accuracy. When `LASER_SIZE_KEYS` is on, the `LASER_KEYS` testing keys in `input/controller.py` (1/2 for P1, 9/0 for P2) resize lasers through `App.handle_key`.

**Target types:** `config.TARGET_TYPES` maps a name to `weight` (relative spawn chance), `radius` (also the hitbox), `speed` and `life` ((min, max) ranges), `points` and `color`. `Game` keeps its own checked copy in `game.target_types`. Every change goes through `check_target_type`, so bad values raise a `ValueError` that names the type and setting. Change types at runtime with `set_target_type` / `load_target_types` / `set_ramp`, or add a target with `spawn_target(kind)`. A target copies its type's values when it spawns, so changes only affect new targets. The difficulty ramp (`TARGET_RAMP*`) scales size and speed by round progress at spawn time. `Player.score` is points and `Player.targets` is the hit count; ranking uses points. F5 (`App.reload_target_settings`) re-runs config.py with `runpy` and applies only the `RELOADABLE` names; on any error it keeps the current settings. Hit events are `("target", idx, x, y, points, color)`, where points already include the streak multiplier.

**Streak multiplier:** `Player.streak` counts shots in a row that hit something (a piercing shot through several targets is +1), and `Player.multiplier` is derived from it using `STREAK_STEP` / `STREAK_MAX`. A shot that hits nothing resets it. The model emits `("streak_up", idx, mult)` and `("streak_lost", idx, mult)` for feedback; audio ignores events it has no sound for.

**Slide switch:** `config.SLIDE = False` keeps every blaster at a fixed spot (`Game.update` ignores the controller's `slide`), so blasters only turn and fire. `KeyboardController(slide=False)` makes the slide keys (A/D, J/L) turn instead; `KeyMap.describe(slide)` gives the matching ready-screen hint. Rails are not drawn, and `calibrate_blaster.py` skips the slide step and keeps the hub's previous `slide_end`.

**Configuration:** every tunable lives in `game/config.py`. `MODES` drives the menu (a player count must not exceed `len(PLAYERS)`). `PLAYERS` sets each player's name, colour, shape and edge (both bottom). Players sharing an edge are spaced equally along it (`Game._place_players`: player k of m at (k+1)/(m+1)); with the slide off each stays at `Player.station`. `Game.target_bounds` (from `_reachable_bounds`) keeps target spawning and bouncing where every player can aim within `AIM_LIMIT`, so moving blasters or resizing the arena never makes targets unhittable. `SOLO_EDGE` overrides the edge in solo mode. `HUB_NAMES` lists the Bluetooth hub names in player order. The per-player lists (`PLAYERS`, `LASER_*`, `KEYMAPS`, `HUB_NAMES`) are all in player order, so a new player needs an entry in each.

**Hardware path:**
- `hub/blaster_hub.py` is MicroPython that runs **on the hub**, not the PC (Pybricks API only). The PC downloads and starts it automatically on connect. It prints `slide_deg turn_deg force_tenths_N` lines on change (up to 100/s), plus a heartbeat every 200 ms. Angles are zeroed at program start, so the blaster must begin at its home pose. Motor/sensor ports (slide B, turn F, force D) are set at the top of this file; if you change them, update the comment there and the README's wiring step too.
- `input/hub_controller.py`: `HubLink` runs pybricksdev BLE in a background thread with its own asyncio loop, so the game loop never blocks on Bluetooth. It reconnects automatically. When readings go stale (`STALE_SECONDS`), the controller holds its position and stops firing. `Calibration` maps raw readings to `ControllerState` and is stored per hub name in `calibration.json` (gitignored, hardware-specific).
- `TravelTracker` (in `input/hub_controller.py`) handles overtravel: instead of clamping at the calibrated ends, it learns how far each axis really reaches (capped by `config.OVERTRAVEL_ALLOWANCE`) and squeezes that onto the limits, so there is no dead zone when a blaster is pushed past an end. It resets when `HubLink.sessions` changes, because the hub re-zeroes its angles on reconnect. `Calibration.to_state` is still the plain clamped mapping; the game and the monitor tool use `normalize` + `TravelTracker` instead.
- `calibration.json` entries may carry extra hand-written fields such as `note`; the loader ignores them and `save_calibration` preserves them.
- Controllers are created lazily and cached in `App.controllers`, so switching menu modes never reconnects a hub. Players with no entry in `HUB_NAMES` fall back to the keyboard.
- `hub/latency_hub.py` and `tools/latency_test.py` belong to the earlier BLE-broadcast experiment. Broadcast was rejected (about 10 updates/s) in favour of a connected link.

**Assets:** `game/assets.py` resolves files from the project root, and every lookup returns `None` if the file is missing, so the game runs silently with no assets. The expected file names are in `assets/README.md`. Record third-party assets in `assets/CREDITS.md`.
