"""Connect to a blaster, calibrate it, or just watch its readings.

    python tools/calibrate_blaster.py              # guided calibration, saved to calibration.json
    python tools/calibrate_blaster.py --monitor    # live readings + update rate (connection/latency check)
    python tools/calibrate_blaster.py --name "Blaster 2"

The hub must be on, running Pybricks firmware, and NOT connected to Pybricks Code
or another app. The program on the hub (hub/blaster_hub.py) is started for you.
Start with the blaster at HOME (see below) and aimed straight ahead.
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from game import config as C  # noqa: E402
from input.hub_controller import (  # noqa: E402
    Calibration, HubLink, TravelTracker, load_calibration, save_calibration,
)

MIN_TRAVEL = 30    # motor degrees: the slide must move at least this much
MIN_TURN = 10      # motor degrees: the turn must move at least this much
MIN_PRESS = 30     # tenths of a newton: a "firm press" must reach at least 3 N


def compute_calibration(home, end, turned, idle_force_max, press_peak, slide=True, keep_slide_end=360.0):
    """Pure calibration math. home/end/turned are raw (slide, turn) pairs.

    Raw angles are relative to hub program start, so only differences are used.
    With slide=False the slide is not measured: slide_end keeps `keep_slide_end`
    (the hub's previous value), so turning the slide back on later still works.
    Raises ValueError with a message the user can act on.
    """
    if slide:
        travel = end[0] - home[0]
        if abs(travel) < MIN_TRAVEL:
            raise ValueError(f"The slide barely moved ({travel} degrees). Slide all the way to the other end.")
    else:
        travel = keep_slide_end
    turn_delta = turned[1] - home[1]
    if abs(turn_delta) < MIN_TURN:
        raise ValueError(f"The turn barely moved ({turn_delta} degrees). Turn the blaster about 45 degrees.")
    if press_peak < MIN_PRESS:
        raise ValueError(f"The force sensor only reached {press_peak / 10:.1f} N. Press it firmly during the 3 seconds.")
    threshold = max(int(press_peak * 0.4), idle_force_max + 5)
    return Calibration(
        slide_zero=0.0,
        slide_end=float(travel),
        aim_zero=0.0,
        aim_sign=1 if turn_delta > 0 else -1,
        aim_scale=1.0,
        fire_threshold=threshold,
    )


def wait_for_data(link, timeout=45):
    start = time.time()
    last = None
    while link.latest is None:
        if link.status != last:
            print(f"  {link.status}")
            last = link.status
        if time.time() - start > timeout:
            sys.exit("Timed out waiting for the hub. Is it on, running Pybricks firmware, and not "
                     "connected to another app?")
        time.sleep(0.1)
    print("  receiving data from the hub\n")


def raw(link):
    slide, turn, force, _ = link.latest
    return slide, turn, force


def monitor(link, calibration):
    print("Live readings (Ctrl+C to stop). Move, turn and press the blaster.\n"
          "Try pushing it past the ends: the mapped values follow it back at once (OVERTRAVEL_ALLOWANCE).\n")
    travel = TravelTracker(C.AIM_LIMIT, C.OVERTRAVEL_ALLOWANCE)   # the same mapping the game uses
    try:
        while True:
            s, t, f = raw(link)
            slide, aim = travel.update(*calibration.normalize(s, t))
            fire = f >= calibration.fire_threshold
            print(f"\rraw slide {s:6d}  turn {t:6d}  force {f / 10:4.1f} N   ->   "
                  f"slide {slide:4.2f}  aim {aim:7.1f} deg  fire {int(fire)}   "
                  f"{link.rate_hz():4.0f} readings/s ", end="", flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        print()


def calibrate(link, edge, name):
    home_end = "LEFT of the screen" if edge in ("top", "bottom") else "TOP of the screen"
    far_end = "RIGHT" if edge in ("top", "bottom") else "BOTTOM"
    print(f"Calibrating '{name}'. The blaster sits on the {edge} edge.\n")

    if C.SLIDE:
        input(f"1. Put the blaster at its HOME end (the end that is the {home_end}), aimed straight "
              f"into the arena. Press Enter. ")
    else:
        input("1. Aim the blaster straight into the arena. Press Enter. ")
    home = raw(link)[:2]
    idle_max = raw(link)[2]

    if C.SLIDE:
        input(f"2. Slide it all the way to the other end ({far_end} side). Press Enter. ")
        end = raw(link)[:2]
        input("3. Slide back to home, then turn the blaster CLOCKWISE (seen from above) about 45 degrees "
              "and hold it there. Press Enter. ")
    else:
        end = home   # slide is switched off (config.SLIDE): nothing to measure
        print("2. (Slide step skipped: the slide is switched off in game/config.py.)")
        input("3. Turn the blaster CLOCKWISE (seen from above) about 45 degrees and hold it there. "
              "Press Enter. ")
    turned = raw(link)[:2]
    # The slide must be back at home for the turn reading to be comparable, but only the turn matters.

    input("4. Release everything. When you press Enter, press the force sensor firmly and hold it for "
          "3 seconds. ")
    peak = 0
    end_time = time.time() + 3
    while time.time() < end_time:
        peak = max(peak, raw(link)[2])
        time.sleep(0.01)

    try:
        previous, _ = load_calibration(name)
        cal = compute_calibration(home, end, turned, idle_max, peak,
                                  slide=C.SLIDE, keep_slide_end=previous.slide_end)
    except ValueError as exc:
        sys.exit(f"\nCalibration failed: {exc}\nNothing was saved. Run it again.")

    save_calibration(name, cal)
    print(f"\nSaved to calibration.json for '{name}':")
    print(f"  slide travel   {cal.slide_end:.0f} motor degrees")
    print(f"  aim direction  {'normal' if cal.aim_sign > 0 else 'reversed'} (1 motor degree = {cal.aim_scale} aim degree)")
    print(f"  fire threshold {cal.fire_threshold / 10:.1f} N (your press peaked at {peak / 10:.1f} N)")
    print("\nCheck it with:  python tools/calibrate_blaster.py --monitor")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", default=C.HUB_NAMES[0], help="Bluetooth name of the hub")
    parser.add_argument("--edge", default=C.SOLO_EDGE, choices=["top", "bottom", "left", "right"],
                        help="which arena edge this blaster is on (default: the solo edge)")
    parser.add_argument("--monitor", action="store_true", help="only show live readings")
    args = parser.parse_args()

    print(f"Connecting to hub '{args.name}'...")
    link = HubLink(args.name)
    try:
        wait_for_data(link)
        if args.monitor:
            calibration, found = load_calibration(args.name)
            if not found:
                print("(no calibration saved for this hub yet; showing default mapping)\n")
            monitor(link, calibration)
        else:
            calibrate(link, args.edge, args.name)
    finally:
        link.close()


if __name__ == "__main__":
    main()
