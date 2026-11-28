"""Latency / jitter test for Pybricks BLE broadcast.

Listens for packets from hubs running hub/latency_hub.py and reports, per
hub channel: packet rate, inter-arrival gaps (mean / p50 / p95 / max), and
dropped packets (gaps in the hub's sequence number).

This measures how often fresh input reaches the PC. It does NOT measure
end-to-end latency (motion -> pixels); do that with a 240 fps phone camera.

Usage:
    python tools/latency_test.py --selftest
    python tools/latency_test.py --duration 20
    python tools/latency_test.py --duration 20 --channels 1 2 3 4 --csv out.csv
"""

import argparse
import asyncio
import csv
import statistics
import struct
import sys
import time
from collections import defaultdict

LEGO_COMPANY_ID = 0x0397

# Pybricks broadcast value types (header byte = type << 5 | length)
T_SINGLE, T_TRUE, T_FALSE, T_INT, T_FLOAT, T_STR, T_BYTES = range(7)


def decode(payload: bytes):
    """Decode manufacturer data (company ID already stripped by bleak).

    Returns (channel, value). value is a list, or the bare object when the
    hub broadcast a single object.
    """
    channel = payload[0]
    i = 1
    values = []
    single = False
    while i < len(payload):
        header = payload[i]
        kind, n = header >> 5, header & 0x1F
        i += 1
        raw = payload[i : i + n]
        i += n
        if kind == T_SINGLE:
            single = True
        elif kind == T_TRUE:
            values.append(True)
        elif kind == T_FALSE:
            values.append(False)
        elif kind == T_INT:
            values.append(int.from_bytes(raw, "little", signed=True))
        elif kind == T_FLOAT:
            values.append(struct.unpack("<f", raw)[0])
        elif kind == T_STR:
            values.append(raw.decode("utf-8"))
        elif kind == T_BYTES:
            values.append(bytes(raw))
        else:
            raise ValueError(f"unknown type {kind}")
    return channel, (values[0] if single else values)


def selftest():
    # Examples from the Pybricks BLE broadcast spec (company ID stripped).
    ex1 = bytes([0x01, 0x61, 0x64, 0x84, 0x00, 0x00, 0x80, 0x3F, 0xA2, 0x68, 0x69, 0x20])
    ex2 = bytes([0x01, 0x00, 0x61, 0x64])
    assert decode(ex1) == (1, [100, 1.0, "hi", True]), decode(ex1)
    assert decode(ex2) == (1, 100), decode(ex2)
    print("decoder selftest OK")


class Stats:
    def __init__(self):
        self.arrivals = []  # perf_counter seconds
        self.seqs = []
        self.rows = []  # for CSV

    def add(self, t, values):
        self.arrivals.append(t)
        self.seqs.append(values[0])
        self.rows.append((t, *values))

    def dropped(self):
        lost = 0
        for a, b in zip(self.seqs, self.seqs[1:]):
            step = (b - a) % 30000  # hub wraps seq at 30000
            if step > 1:
                lost += step - 1
        return lost


def pct(sorted_vals, p):
    return sorted_vals[min(len(sorted_vals) - 1, int(len(sorted_vals) * p))]


def report(stats, duration):
    print(f"\n{'hub':>4} {'pkts':>6} {'Hz':>6} {'mean':>7} {'p50':>7} {'p95':>7} {'max':>7} {'dropped':>8}   (gaps in ms)")
    for ch in sorted(stats):
        s = stats[ch]
        if len(s.arrivals) < 2:
            print(f"{ch:>4} {len(s.arrivals):>6}  not enough packets")
            continue
        gaps = sorted((b - a) * 1000 for a, b in zip(s.arrivals, s.arrivals[1:]))
        hz = len(s.arrivals) / duration
        print(
            f"{ch:>4} {len(s.arrivals):>6} {hz:>6.1f} {statistics.mean(gaps):>7.1f} "
            f"{pct(gaps, 0.5):>7.1f} {pct(gaps, 0.95):>7.1f} {gaps[-1]:>7.1f} {s.dropped():>8}"
        )
    print("\nFor controls to feel immediate, aim for p95 gap under ~30 ms per hub.")


async def run(duration, channels, csv_path):
    from bleak import BleakScanner  # imported here so --selftest needs no bleak

    stats = defaultdict(Stats)
    last_seq = {}

    def on_adv(device, adv):
        data = adv.manufacturer_data.get(LEGO_COMPANY_ID)
        if not data:
            return
        t = time.perf_counter()
        try:
            channel, values = decode(bytes(data))
        except Exception:
            return
        if channels and channel not in channels:
            return
        if not isinstance(values, list) or len(values) < 5:
            return
        # Windows can repeat the same advertisement; keep only new samples.
        if last_seq.get(channel) == values[0]:
            return
        last_seq[channel] = values[0]
        stats[channel].add(t, values)

    print(f"Scanning for {duration}s... move motors / press the force sensors.")
    async with BleakScanner(on_adv):
        for remaining in range(int(duration), 0, -1):
            await asyncio.sleep(1)
            seen = ", ".join(f"{c}:{len(s.arrivals)}" for c, s in sorted(stats.items())) or "none yet"
            print(f"  {remaining:>3}s left   packets per hub -> {seen}")

    report(stats, duration)

    if csv_path:
        with open(csv_path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["hub", "arrival_s", "seq", "hub_ms", "slide", "turn", "force"])
            for ch in sorted(stats):
                for row in stats[ch].rows:
                    w.writerow([ch, *row])
        print(f"Wrote {csv_path}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--duration", type=float, default=15, help="seconds to listen")
    p.add_argument("--channels", type=int, nargs="*", help="only these hub channels")
    p.add_argument("--csv", help="write raw samples to this CSV file")
    p.add_argument("--selftest", action="store_true", help="check the decoder and exit")
    args = p.parse_args()

    if args.selftest:
        selftest()
        return
    asyncio.run(run(args.duration, set(args.channels or []), args.csv))


if __name__ == "__main__":
    sys.exit(main())
