# Latency probe: a copy of blaster_hub.py's reading loop for tools/blaster_latency.py.
# Do not run it by hand: the tool downloads it (with WAIT_MS / DEADBAND filled in) and starts it.
#
# The same as blaster_hub.py, plus:
#   - every reading line starts with the hub's clock in ms: "<ms> <lt> <lf> <rt> <rf>",
#     so the PC can see readings piling up (arriving later and later than they were made);
#   - a "p" sent from the PC is answered straight away with "pong <ms>" (round-trip time).

from pybricks.hubs import PrimeHub
from pybricks.pupdevices import Motor, ForceSensor
from pybricks.parameters import Port
from pybricks.tools import wait, StopWatch
from usys import stdin
from uselect import poll

WAIT_MS = 10      # loop pause, as in blaster_hub.py (the tool replaces this line)
DEADBAND = 0      # a turn must change by MORE than this many degrees to send a line (replaced too)

PORTS = (
    (Port.A, Port.E),   # left blaster: turn motor, force sensor
    (Port.B, Port.F),   # right blaster: turn motor, force sensor
)

hub = PrimeHub()


def attach(make, port):
    try:
        return make(port)
    except OSError:
        print("missing", port)
        return None


blasters = []
for turn_port, force_port in PORTS:
    turn = attach(Motor, turn_port)
    if turn:
        turn.reset_angle(0)
    blasters.append((turn, attach(ForceSensor, force_port)))

pc = poll()
pc.register(stdin)
clock = StopWatch()
quiet = StopWatch()
last = None

while True:
    while pc.poll(0):
        if stdin.read(1) in ("p", b"p"):
            print("pong", clock.time())
    now = []
    for turn, force in blasters:
        now.append(turn.angle() if turn else 0)
        now.append(int(force.force() * 10) if force else 0)
    changed = (last is None or abs(now[0] - last[0]) > DEADBAND or abs(now[2] - last[2]) > DEADBAND
               or now[1] != last[1] or now[3] != last[3])
    if changed or quiet.time() > 200:
        print(clock.time(), now[0], now[1], now[2], now[3])
        last = now
        quiet.reset()
    wait(WAIT_MS)
