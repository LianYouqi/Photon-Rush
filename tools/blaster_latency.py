"""Measure the delay between the blasters and the PC.

Runs hub/latency_probe.py (the game's hub loop plus timestamps and a ping reply) on the hub
and reports, live and as a summary:
  - readings/s      how often fresh input arrives
  - ping            round trip PC -> hub -> PC; half of it is roughly the one-way delay
  - backlog         how much LATER than the quickest one each reading arrived. Near 0 is
                    good. If it grows while you turn a blaster, readings are queueing up
                    on the way: the hub sends more than Bluetooth can carry.
Each is split into "still" (no blaster moving) and "moving" (a blaster turning).

Usage (close the game first; only one program can use the hub at a time):
    python tools/blaster_latency.py                         # 20 s, the game's settings
    python tools/blaster_latency.py --wait 20 --deadband 1  # try other hub settings
    python tools/blaster_latency.py --selftest              # check the maths, no hub needed
While it runs: keep both blasters still for a few seconds, then turn them back and forth
quickly, and press the triggers.
"""

import argparse
import asyncio
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from game import config as C                      # noqa: E402
from input.hub_controller import connect_pybricks  # noqa: E402

PROBE = ROOT / "hub" / "latency_probe.py"


def probe_source(wait_ms, deadband):
    src = PROBE.read_text()
    for name, value in (("WAIT_MS", wait_ms), ("DEADBAND", deadband)):
        line = next(l for l in src.splitlines() if l.startswith(f"{name} = "))
        src = src.replace(line, f"{name} = {int(value)}")
    return src


def pct(values, p):
    if not values:
        return float("nan")
    s = sorted(values)
    return s[min(len(s) - 1, int(p / 100 * len(s)))]


def summarize(readings, pings):
    """readings: (arrival s, hub ms, (lt, lf, rt, rf)); pings: round-trip seconds.
    Returns a dict of stats in ms. Pure maths, so it can be tested without a hub."""
    if not readings:
        return {"count": 0}
    offsets = [arr - ms / 1000 for arr, ms, _ in readings]
    base = min(offsets)
    still, moving = [], []
    prev = None
    for (arr, ms, v), off in zip(readings, offsets):
        is_moving = prev is not None and (v[0] != prev[0] or v[2] != prev[2])
        (moving if is_moving else still).append((off - base) * 1000)
        prev = v
    span = readings[-1][0] - readings[0][0]
    gaps = [(b[0] - a[0]) * 1000 for a, b in zip(readings, readings[1:])]
    return {"count": len(readings), "rate": len(readings) / span if span > 0 else 0.0,
            "gap_p95": pct(gaps, 95),
            "still_p50": pct(still, 50), "still_p95": pct(still, 95),
            "moving_p50": pct(moving, 50), "moving_p95": pct(moving, 95),
            "moving_max": max(moving) if moving else float("nan"), "moving_n": len(moving),
            "ping_p50": pct([p * 1000 for p in pings], 50), "ping_p95": pct([p * 1000 for p in pings], 95),
            "ping_n": len(pings)}


def report(s):
    if not s.get("count"):
        print("No readings arrived. Is the hub on, and the game closed?")
        return
    print(f"\nReadings: {s['count']} at {s['rate']:.0f}/s (95% of gaps under {s['gap_p95']:.0f} ms)")
    print(f"Ping (round trip): typical {s['ping_p50']:.0f} ms, slow {s['ping_p95']:.0f} ms "
          f"({s['ping_n']} pings) -> one-way roughly {s['ping_p50'] / 2:.0f} ms")
    print(f"Backlog while still:  typical {s['still_p50']:.0f} ms, slow {s['still_p95']:.0f} ms")
    if s["moving_n"]:
        print(f"Backlog while moving: typical {s['moving_p50']:.0f} ms, slow {s['moving_p95']:.0f} ms, "
              f"worst {s['moving_max']:.0f} ms")
        if s["moving_p95"] > 60:
            print("-> Readings pile up while turning: the hub sends more than Bluetooth carries.\n"
                  "   Try --wait 20 or --deadband 1 and compare.")
        else:
            print("-> No pile-up while turning.")
    else:
        print("Nothing moved: turn a blaster during the test to measure the moving case.")


async def run(name, seconds, wait_ms, deadband):
    print(f"Connecting to hub '{name}' (close the game first)...")
    hub = await connect_pybricks(name)
    readings, pings, sent = [], [], []
    buf = bytearray()

    def on_stdout(chunk):
        now = time.perf_counter()
        buf.extend(chunk)
        while (i := buf.find(b"\n")) >= 0:
            parts = bytes(buf[:i]).split()
            del buf[: i + 1]
            if parts[:1] == [b"pong"] and sent:
                pings.append(now - sent.pop(0))
            elif len(parts) == 5:
                try:
                    ms, *v = (int(p) for p in parts)
                except ValueError:
                    continue
                readings.append((now, ms, tuple(v)))

    sub = hub.stdout_observable.subscribe(on_stdout)
    with tempfile.TemporaryDirectory() as tmp:
        program = Path(tmp) / "latency_probe.py"
        program.write_text(probe_source(wait_ms, deadband))
        try:
            await hub.run(str(program), wait=False, print_output=False, line_handler=False)
            print(f"Running with WAIT_MS={wait_ms}, DEADBAND={deadband} for {seconds:g} s.")
            print("Keep the blasters still for a few seconds, then turn them quickly and press the triggers.\n")
            start = time.perf_counter()
            next_ping = start
            while (now := time.perf_counter()) - start < seconds:
                if now >= next_ping:
                    sent.append(time.perf_counter())
                    await hub.write(b"p")
                    next_ping = now + 0.25
                if readings:
                    base = min(arr - ms / 1000 for arr, ms, _ in readings)
                    arr, ms, v = readings[-1]
                    rate = sum(1 for r in readings[-200:] if now - r[0] <= 1.0)
                    ping = f"{pings[-1] * 1000:4.0f}" if pings else "   -"
                    print(f"\r{now - start:4.0f}s  {rate:4d}/s  ping {ping} ms  "
                          f"backlog {(arr - ms / 1000 - base) * 1000:4.0f} ms  newest {v}   ", end="", flush=True)
                await asyncio.sleep(0.05)
        finally:
            sub.dispose()
            for cleanup in (hub.stop_user_program, hub.disconnect):
                try:
                    await cleanup()
                except Exception:
                    pass
    print()
    report(summarize(readings, pings))


def selftest():
    # 100 readings/s; still for 1 s, then moving with a backlog building to 200 ms.
    readings, t = [], 10.0
    for k in range(200):
        ms = k * 10
        moving = k >= 100
        late = 0.02 + (0.002 * (k - 100) if moving else 0.0)
        readings.append((t + ms / 1000 + late, ms, (k if moving else 0, 0, 0, 0)))
    s = summarize(readings, [0.04, 0.05, 0.06])
    assert s["count"] == 200 and 85 < s["rate"] <= 101, s   # arrivals stretch as the backlog grows
    assert s["still_p95"] < 1, s
    assert 190 <= s["moving_max"] <= 200, s
    assert s["ping_p50"] == 50, s
    src = probe_source(25, 2)
    assert "WAIT_MS = 25\n" in src and "DEADBAND = 2\n" in src
    report(s)
    print("\nselftest OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--name", default=C.HUB_NAME, help="hub Bluetooth name (default: config.HUB_NAME)")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--wait", type=int, default=10, help="hub loop pause in ms (the game uses 10)")
    ap.add_argument("--deadband", type=int, default=0, help="degrees a turn must change by to send (game: 0)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
    else:
        asyncio.run(run(args.name, args.seconds, args.wait, args.deadband))


if __name__ == "__main__":
    main()
