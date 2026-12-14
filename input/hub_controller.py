"""Controller for the physical blasters: ONE SPIKE Prime hub running hub/blaster_hub.py,
with both blasters plugged into it, connected over Bluetooth with pybricksdev.

HubLink runs the connection in a background thread so the game loop never waits
on Bluetooth, and keeps the latest reading of both blasters. Each player gets a
HubController for one blaster ("left" or "right"); both share the same HubLink.
HubController turns its blaster's half of the reading into a ControllerState using
that blaster's Calibration, exactly like KeyboardController does for keys.
"""

import asyncio
import json
import math
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from .controller import Controller, ControllerState

ROOT = Path(__file__).resolve().parent.parent
HUB_PROGRAM = ROOT / "hub" / "blaster_hub.py"
CALIBRATION_FILE = ROOT / "calibration.json"
STALE_SECONDS = 1.0   # no reading for this long -> stop firing, hold position

# Which part of the hub's line belongs to which blaster (see hub/blaster_hub.py).
# A reading is (left_turn, left_force, right_turn, right_force).
BLASTERS = ("left", "right")


def blaster_values(reading, blaster):
    """(turn_deg, force_tenths) of one blaster from a full hub reading."""
    i = 2 * BLASTERS.index(blaster)
    return reading[i], reading[i + 1]


def calibration_key(hub_name, blaster):
    """Each blaster has its own calibration entry, e.g. "Buffalo left"."""
    return f"{hub_name} {blaster}"


# ---- calibration --------------------------------------------------------

@dataclass
class Calibration:
    """Maps raw hub readings to game values. Raw angles are relative to the
    pose the blaster was in when the hub program started (home, aimed straight)."""
    slide_zero: float = 0.0
    slide_end: float = 360.0     # slide motor angle at the far end of the track
    aim_zero: float = 0.0
    aim_sign: int = 1            # +1 or -1 so that turning clockwise gives positive aim
    aim_scale: float = 1.0       # game degrees per motor degree (change if the turn is geared)
    fire_threshold: int = 20     # force in tenths of a newton that counts as a press

    def normalize(self, slide_raw, turn_raw):
        """(slide, aim) with NO limits applied: slide is 0 at home and 1 at the far end, but goes
        below 0 or above 1 if the blaster is pushed past an end; aim is in game degrees."""
        span = self.slide_end - self.slide_zero
        slide = 0.5 if span == 0 else (slide_raw - self.slide_zero) / span
        aim = (turn_raw - self.aim_zero) * self.aim_sign * self.aim_scale
        return slide, aim

    def to_state(self, slide_raw, turn_raw, force_raw) -> ControllerState:
        """The plain mapping: anything past an end is clamped (see TravelTracker for why
        the game itself does not use this)."""
        slide, aim = self.normalize(slide_raw, turn_raw)
        return ControllerState(min(1.0, max(0.0, slide)), aim, force_raw >= self.fire_threshold)


# ---- overtravel ---------------------------------------------------------

KNEE = 0.5   # the inner half of each axis stays exactly 1:1; overtravel is absorbed in the outer half


def _squeeze(u, lo, hi):
    """Map one axis onto -1..1. `u` is the blaster's position (-1..1 inside its calibrated range);
    `lo` <= -1 and `hi` >= 1 are the furthest it has actually been. Positions within KNEE of the
    centre pass through unchanged; the rest is compressed so the furthest position lands exactly
    on +-1. There is never a flat spot at either end."""
    u = min(hi, max(lo, u))
    reach = hi if u >= 0 else -lo
    m = abs(u)
    if m > KNEE:
        m = KNEE + (m - KNEE) * (1.0 - KNEE) / (reach - KNEE)
    return math.copysign(m, u)


class TravelTracker:
    """Fixes the overtravel dead zone ("windup").

    A blaster can be pushed past the end of its slide, or turned past the aim limit. If the
    game just clamps there, the blaster's real position keeps going while the display stays
    stuck, so you have to come all the way back before anything moves. This remembers the
    furthest each end has really been and treats that as the limit, so moving back responds
    immediately. `allowance` caps how far past the calibrated range it will learn (as a
    fraction of half the range), so one bump or glitch cannot distort the whole mapping;
    0 turns this off. Call reset() when the hub restarts, because its angles re-zero.
    """

    def __init__(self, aim_limit=75.0, allowance=0.5):
        self.aim_limit = float(aim_limit)
        self.allowance = max(0.0, float(allowance))
        self.reset()

    def reset(self):
        self.slide_lo = self.aim_lo = -1.0
        self.slide_hi = self.aim_hi = 1.0

    def _widen(self, lo, hi, u):
        cap = 1.0 + self.allowance
        return max(-cap, min(lo, u)), min(cap, max(hi, u))

    def update(self, slide, aim):
        """From Calibration.normalize()'s unclamped (slide, aim) to the (slide 0..1, aim degrees)
        the game should see."""
        s, a = 2.0 * slide - 1.0, aim / self.aim_limit
        self.slide_lo, self.slide_hi = self._widen(self.slide_lo, self.slide_hi, s)
        self.aim_lo, self.aim_hi = self._widen(self.aim_lo, self.aim_hi, a)
        return ((_squeeze(s, self.slide_lo, self.slide_hi) + 1.0) / 2.0,
                _squeeze(a, self.aim_lo, self.aim_hi) * self.aim_limit)


# ---- smoothing ----------------------------------------------------------

class OneEuroFilter:
    """Adaptive smoothing (the "1 euro filter", Casiez et al. 2012) for the aim.

    The hub's angle comes in whole degrees, wobbles by a degree or so at rest, and arrives
    over Bluetooth in bursts, so the raw aim twitches and steps. This smooths a lot while
    the blaster is still or turning slowly (no twitching) and less and less the faster it
    turns (fast flicks stay quick). Run it every frame, so the aim also glides between bursts.
      min_cutoff  Hz: lower = smoother when still, but slow turns lag a little more
      beta        how quickly smoothing drops off with speed: higher = less lag on fast turns
    """

    def __init__(self, min_cutoff=1.5, beta=0.08, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = float(min_cutoff), float(beta), float(d_cutoff)
        self.reset()

    def reset(self):
        self.value = None
        self.speed = 0.0

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, x, dt):
        if self.value is None:
            self.value = float(x)
            return self.value
        if dt <= 0:
            return self.value
        raw_speed = (x - self.value) / dt
        self.speed += self._alpha(self.d_cutoff, dt) * (raw_speed - self.speed)
        cutoff = self.min_cutoff + self.beta * abs(self.speed)
        self.value += self._alpha(cutoff, dt) * (x - self.value)
        return self.value


def load_calibration(hub_name, path=CALIBRATION_FILE):
    """Returns (Calibration, found). Missing file/entry gives defaults and found=False."""
    try:
        entry = json.loads(Path(path).read_text()).get(hub_name)
    except (OSError, ValueError):
        entry = None
    if not isinstance(entry, dict):
        return Calibration(), False
    names = {f.name for f in fields(Calibration)}
    return Calibration(**{k: v for k, v in entry.items() if k in names}), True


def save_calibration(hub_name, calibration, path=CALIBRATION_FILE):
    path = Path(path)
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        data = {}
    # Keep anything else written by hand in this hub's entry (e.g. a "note"), so
    # recalibrating a blaster never erases it. load_calibration ignores unknown keys.
    old = data.get(hub_name)
    names = {f.name for f in fields(Calibration)}
    notes = {k: v for k, v in old.items() if k not in names} if isinstance(old, dict) else {}
    data[hub_name] = {**notes, **asdict(calibration)}
    path.write_text(json.dumps(data, indent=2))


# ---- reading the hub's output ------------------------------------------

def parse_reading(line):
    """'12 30 -5 0' -> (12, 30, -5, 0). Anything else (noise, partial line, a "missing" notice
    from the hub) -> None."""
    parts = line.split()
    if len(parts) != 2 * len(BLASTERS):
        return None
    try:
        return tuple(int(p) for p in parts)
    except ValueError:
        return None


class ReadingParser:
    """Turns arbitrary chunks of hub stdout into complete readings."""

    def __init__(self):
        self._buf = bytearray()

    def feed(self, chunk):
        self._buf.extend(chunk)
        readings = []
        while (i := self._buf.find(b"\n")) >= 0:
            line = bytes(self._buf[:i])
            del self._buf[: i + 1]
            reading = parse_reading(line)
            if reading:
                readings.append(reading)
        if len(self._buf) > 256:   # junk with no newline; don't grow forever
            self._buf.clear()
        return readings


# ---- connection ----------------------------------------------------------

async def connect_pybricks(name):
    from pybricksdev.ble import find_device
    from pybricksdev.connections.pybricks import PybricksHubBLE

    device = await find_device(name, timeout=15)
    hub = PybricksHubBLE(device)
    await hub.connect()
    return hub


def pybricks_is_connected(hub):
    from pybricksdev.connections import ConnectionState

    return hub.connection_state_observable.value == ConnectionState.CONNECTED


class HubLink:
    """Keeps one hub connected, running blaster_hub.py, and remembers its latest reading
    (both blasters). Shared by the two players' HubControllers.

    `connect` and `is_connected` can be replaced (used by tests, and later for USB).
    """

    def __init__(self, name, connect=connect_pybricks, is_connected=pybricks_is_connected,
                 program=HUB_PROGRAM, retry_delay=2.0, start=True):
        self.name = name
        self.program = program
        self.latest = None            # (reading, perf_counter): the newest reading and when it came
        self.connected = False
        self.sessions = 0             # how many times the program has been (re)started on the hub
        self.status = "starting"
        self._connect = connect
        self._is_connected = is_connected
        self._retry_delay = retry_delay
        self._arrivals = deque(maxlen=300)
        self._stop = threading.Event()
        self._loop = None
        self._task = None
        self._thread = threading.Thread(target=self._run, name=f"hub-{name}", daemon=True)
        if start:
            self._thread.start()

    def rate_hz(self):
        """Readings received per second over the last second."""
        now = time.perf_counter()
        return float(sum(1 for t in list(self._arrivals) if now - t <= 1.0))

    def close(self):
        """Safe to call more than once (both players' controllers close the shared link)."""
        self._stop.set()
        if self._loop and self._task and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._task.cancel)
        if self._thread.is_alive():
            self._thread.join(timeout=5)

    # ---- background thread ----
    def _run(self):
        self._loop = asyncio.new_event_loop()
        self._task = self._loop.create_task(self._main())
        try:
            self._loop.run_until_complete(self._task)
        except asyncio.CancelledError:
            pass
        finally:
            self._loop.close()

    async def _main(self):
        while not self._stop.is_set():
            try:
                await self._session()
            except Exception as exc:
                self.status = f"error: {exc!r}"
            self.connected = False
            if self._stop.is_set():
                break
            print(f"[{self.name}] {self.status}; retrying in {self._retry_delay:g}s")
            await asyncio.sleep(self._retry_delay)

    async def _session(self):
        self.status = f"looking for hub '{self.name}'"
        hub = await self._connect(self.name)
        parser = ReadingParser()

        def on_stdout(chunk):
            for reading in parser.feed(chunk):
                now = time.perf_counter()
                self.latest = (reading, now)
                self._arrivals.append(now)

        subscription = hub.stdout_observable.subscribe(on_stdout)
        try:
            self.status = "starting program on hub"
            await hub.run(str(self.program), wait=False, print_output=False, line_handler=False)
            self.sessions += 1
            self.connected = True
            self.status = "connected"
            print(f"[{self.name}] connected")
            while not self._stop.is_set() and self._is_connected(hub):
                await asyncio.sleep(0.2)
            self.status = "disconnected"
        finally:
            self.connected = False
            subscription.dispose()
            for cleanup in (hub.stop_user_program, hub.disconnect):
                try:
                    await cleanup()
                except Exception:
                    pass


class HubController(Controller):
    """One blaster ("left" or "right") on the shared hub. The blasters have no slide any more,
    so the slide reading is always 0 (config.SLIDE must be False)."""

    def __init__(self, name, blaster, calibration=None, link=None, aim_limit=75.0, overtravel=0.5,
                 smoothing=None):
        """smoothing: (min_cutoff, beta) for the aim's OneEuroFilter, or None for raw aim."""
        if blaster not in BLASTERS:
            raise ValueError(f"blaster must be one of {BLASTERS}, got {blaster!r}")
        self.name = name
        self.blaster = blaster
        self.calibration = calibration or Calibration()
        self.link = link or HubLink(name)
        self.travel = TravelTracker(aim_limit, overtravel)
        self.smoother = OneEuroFilter(*smoothing) if smoothing else None
        self._session = getattr(self.link, "sessions", 0)

    @property
    def connected(self):
        return self.link.connected

    def status(self):
        """How this blaster's link is doing, for the screen: (state, words), where state is "ok",
        "waiting" (not connected yet) or "lost" (it was working, now it is not)."""
        latest = getattr(self.link, "latest", None)
        if not getattr(self.link, "connected", False):
            return ("waiting", f"looking for hub '{self.name}'") if latest is None else ("lost", "reconnecting")
        if latest is None:
            return "waiting", "starting"
        if time.perf_counter() - latest[1] > STALE_SECONDS:
            return "lost", "no signal"
        return "ok", "connected"

    def poll(self, dt: float) -> ControllerState:
        latest = self.link.latest
        if latest is None:
            return ControllerState()            # no data yet: centered, not firing
        reading, t = latest
        turn_raw, force = blaster_values(reading, self.blaster)
        session = getattr(self.link, "sessions", 0)
        if session != self._session:            # the hub restarted: its angles re-zeroed
            self._session = session
            self.travel.reset()
            if self.smoother:
                self.smoother.reset()
        slide, aim = self.travel.update(*self.calibration.normalize(0, turn_raw))
        if self.smoother:
            aim = self.smoother(aim, dt)
        state = ControllerState(slide, aim, force >= self.calibration.fire_threshold)
        if time.perf_counter() - t > STALE_SECONDS:
            state.fire = False                  # hub went quiet: hold position, never fire
        return state

    def close(self):
        self.link.close()
