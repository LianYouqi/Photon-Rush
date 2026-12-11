# Pybricks program for BOTH blasters on one hub. The PC (input/hub_controller.py)
# downloads and starts this automatically when the game connects, so you do not
# need to flash it by hand.
#
# Ports (seen from the players' side of the table):
#   LEFT blaster  (P1): turn motor A, force sensor E
#   RIGHT blaster (P2): turn motor B, force sensor F
# If you rewire, change the PORTS table below, then the README's wiring step too.
#
# START POSE: the angles are zeroed when the program starts, so aim both blasters
# straight ahead before launching the game.
#
# Output: one line per change, "<left_turn_deg> <left_force> <right_turn_deg> <right_force>"
# (force in tenths of a newton), at up to 100 lines/s, plus a heartbeat line every 200 ms
# when nothing changes. A blaster that is not plugged in reports 0 0, so one blaster can
# be tested on its own.

from pybricks.hubs import PrimeHub
from pybricks.pupdevices import Motor, ForceSensor
from pybricks.parameters import Port
from pybricks.tools import wait, StopWatch

PORTS = (
    (Port.A, Port.E),   # left blaster: turn motor, force sensor
    (Port.B, Port.F),   # right blaster: turn motor, force sensor
)

hub = PrimeHub()


def attach(make, port):
    """The device on this port, or None if nothing (or the wrong thing) is plugged in."""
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

last = None
quiet = StopWatch()

while True:
    now = []
    for turn, force in blasters:
        now.append(turn.angle() if turn else 0)
        now.append(int(force.force() * 10) if force else 0)
    if now != last or quiet.time() > 200:
        print(now[0], now[1], now[2], now[3])
        last = now
        quiet.reset()
    wait(10)
