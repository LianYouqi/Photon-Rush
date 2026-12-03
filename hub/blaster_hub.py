# Pybricks program for one physical blaster. The PC (input/hub_controller.py)
# downloads and starts this automatically when the game connects, so you do not
# need to flash it by hand.
#
# Ports: A = slide motor, B = turn motor, C = force sensor.
#
# START POSE: the angles are zeroed when the program starts, so put the blaster
# at the HOME end of its track, aimed straight ahead, before launching the game.
#
# Output: one line per change, "<slide_deg> <turn_deg> <force_tenths_of_newton>",
# at up to 100 lines/s, plus a heartbeat line every 200 ms when nothing changes.

from pybricks.hubs import PrimeHub
from pybricks.pupdevices import Motor, ForceSensor
from pybricks.parameters import Port
from pybricks.tools import wait, StopWatch

hub = PrimeHub()
slide = Motor(Port.B)
turn = Motor(Port.F)
force = ForceSensor(Port.D)

slide.reset_angle(0)
turn.reset_angle(0)

last = None
quiet = StopWatch()

while True:
    now = (slide.angle(), turn.angle(), int(force.force() * 10))
    if now != last or quiet.time() > 200:
        print(now[0], now[1], now[2])
        last = now
        quiet.reset()
    wait(10)
