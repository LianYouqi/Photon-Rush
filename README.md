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

## Status

Scaffold only. No code written yet.
