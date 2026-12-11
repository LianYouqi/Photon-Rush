"""Connect to the blaster hub, calibrate its blasters, or just watch their readings.

    python tools/calibrate_blaster.py                    # calibrate both blasters, one after the other
    python tools/calibrate_blaster.py --blaster left     # calibrate only the left (P1) blaster
    python tools/calibrate_blaster.py --monitor          # live readings of both + update rate
    python tools/calibrate_blaster.py --name "Pybricks Hub"   # a hub other than config.HUB_NAME

Both blasters plug into one hub (ports in hub/blaster_hub.py). The hub must be on, running
Pybricks firmware, and NOT connected to Pybricks Code or another app. The program on the hub
(hub/blaster_hub.py) is started for you. Aim both blasters straight ahead before you start.
Each blaster's calibration is saved in calibration.json as "<hub name> left" / "<hub name> right".
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from game import config as C  # noqa: E402
from input.hub_controller import (  # noqa: E402
    BLASTERS, Calibration, HubLink, TravelTracker, blaster_values, calibration_key,
    load_calibration, save_calibration,
)

MIN_TURN = 10      # motor degrees: the turn must move at least this much
MIN_PRESS = 30     # tenths of a newton: a "firm press" must reach at least 3 N


def compute_calibration(home_turn, turned, idle_force_max, press_peak, keep_slide_end=360.0):
    """Pure calibration math from raw turn angles and forces.

    Raw angles are relative to hub program start, so only differences are used. The blasters
    have no slide, so slide_end just keeps its previous value. Raises ValueError with a message
    the user can act on.
    """
    turn_delta = turned - home_turn
    if abs(turn_delta) < MIN_TURN:
        raise ValueError(f"The turn barely moved ({turn_delta} degrees). Turn the blaster about 45 degrees.")
    if press_peak < MIN_PRESS:
        raise ValueError(f"The force sensor only reached {press_peak / 10:.1f} N. Press it firmly during the 3 seconds.")
    threshold = max(int(press_peak * 0.4), idle_force_max + 5)
    return Calibration(
        slide_zero=0.0,
        slide_end=float(keep_slide_end),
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


def raw(link, blaster):
    """(turn_deg, force_tenths) of one blaster right now."""
    reading, _ = link.latest
    return blaster_values(reading, blaster)


def monitor(link, hub_name):
    print("Live readings of both blasters (Ctrl+C to stop). Turn and press them.\n"
          "Turn past the aim limit: the mapped aim follows you back at once (OVERTRAVEL_ALLOWANCE).\n")
    mapping = {}
    for b in BLASTERS:
        cal, found = load_calibration(calibration_key(hub_name, b))
        if not found:
            print(f"(no calibration saved for the {b} blaster yet; showing the default mapping)")
        mapping[b] = (cal, TravelTracker(C.AIM_LIMIT, C.OVERTRAVEL_ALLOWANCE))   # same mapping as the game
    print()
    try:
        while True:
            parts = []
            for b, (cal, travel) in mapping.items():
                t, f = raw(link, b)
                _, aim = travel.update(*cal.normalize(0, t))
                parts.append(f"{b.upper():5s} turn {t:5d} -> aim {aim:6.1f}  force {f / 10:4.1f} N "
                             f"fire {int(f >= cal.fire_threshold)}")
            print("\r" + "   |   ".join(parts) + f"   {link.rate_hz():4.0f}/s ", end="", flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        print()


def calibrate(link, hub_name, blaster):
    player = f"P{BLASTERS.index(blaster) + 1}"
    key = calibration_key(hub_name, blaster)
    print(f"--- Calibrating the {blaster.upper()} blaster ({player}) ---\n")

    input(f"1. Aim the {blaster} blaster straight into the arena. Press Enter. ")
    home_turn, idle_max = raw(link, blaster)

    input(f"2. Turn the {blaster} blaster CLOCKWISE (seen from above) about 45 degrees and hold it there. "
          "Press Enter. ")
    turned, _ = raw(link, blaster)

    input(f"3. Let go. When you press Enter, press the {blaster} blaster's force sensor firmly and hold "
          "it for 3 seconds. ")
    peak = 0
    end_time = time.time() + 3
    while time.time() < end_time:
        peak = max(peak, raw(link, blaster)[1])
        time.sleep(0.01)

    try:
        previous, _ = load_calibration(key)
        cal = compute_calibration(home_turn, turned, idle_max, peak, keep_slide_end=previous.slide_end)
    except ValueError as exc:
        print(f"\nCalibration of the {blaster} blaster failed: {exc}\nNothing was saved for it. Run it again.\n")
        return False

    save_calibration(key, cal)
    print(f"\nSaved to calibration.json as '{key}':")
    print(f"  aim direction  {'normal' if cal.aim_sign > 0 else 'reversed'} (1 motor degree = {cal.aim_scale} aim degree)")
    print(f"  fire threshold {cal.fire_threshold / 10:.1f} N (your press peaked at {peak / 10:.1f} N)\n")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", default=C.HUB_NAME, help="Bluetooth name of the hub (default: config.HUB_NAME)")
    parser.add_argument("--blaster", choices=[*BLASTERS, "both"], default="both",
                        help="which blaster to calibrate (default: both, one after the other)")
    parser.add_argument("--monitor", action="store_true", help="only show live readings")
    args = parser.parse_args()

    print(f"Connecting to hub '{args.name}'...")
    link = HubLink(args.name)
    try:
        wait_for_data(link)
        if args.monitor:
            monitor(link, args.name)
        else:
            chosen = BLASTERS if args.blaster == "both" else (args.blaster,)
            ok = [calibrate(link, args.name, b) for b in chosen]
            print("Check it with:  python tools/calibrate_blaster.py --monitor")
            if not all(ok):
                sys.exit(1)
    finally:
        link.close()


if __name__ == "__main__":
    main()
