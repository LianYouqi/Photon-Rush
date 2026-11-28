# Tabletop Laser Arena

Four-player laser game. Each player has a physical blaster (slide, turn, press) built on a LEGO SPIKE Prime hub running Pybricks. A PC reads all four hubs and runs the game on a monitor or projector.

## Layout

| Folder | Purpose |
|---|---|
| `hub/` | Pybricks programs that run on the hubs (sample slide, angle, force; send to PC) |
| `input/` | Controller interface, hub transports (BLE broadcast / USB serial), keyboard mock |
| `game/` | Simulation, rendering, audio |
| `tools/` | Latency test and calibration utilities |
| `docs/` | Proposal, notes, latency results |

## Stack

- Hubs: Pybricks firmware (MicroPython)
- PC: Python 3.11+, pygame-ce, bleak, pyserial
- Transport: to be decided by the latency test (BLE broadcast vs USB serial)

## Plan

1. Latency test (1 hub, then 4 hubs)
2. Input layer (`Controller` interface, hub + keyboard implementations)
3. Game core (arena, movement, aim, hitscan, eliminations, respawn, timer)
4. One-blaster prototype with targets
5. Build blasters 2-4 and integrate
6. Visual effects, audio, feedback

## Run the game (keyboard mock, no hardware needed)

```powershell
.\.venv\Scripts\python.exe -m game              # one shooter + moving targets, 90 s round
.\.venv\Scripts\python.exe -m game --players 2 --time 30   # head-to-head (2-4 players)
```

One shooter is the default for now: targets appear and drift around the arena
and the score is targets hit. Players 2-4 are already supported by the
simulation and can be switched on with `--players` (or by changing the default
in `game/main.py`) once their blasters exist.

Enter starts or restarts a round, F11 toggles fullscreen, Esc quits. Key maps
are listed on the start screen.

## Status

- Done: on-screen game (arena, hitscan lasers, timer, scoreboard) driven by a keyboard controller. Single-player target practice is the default; versus mode (eliminations, respawn) works for 2-4 players
- Written but untested on hardware: `hub/latency_hub.py` + `tools/latency_test.py` (BLE broadcast latency test)
- Next: hub-backed `Controller`, sound and visual effects
