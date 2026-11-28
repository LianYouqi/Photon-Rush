# Pybricks program for the latency test. Flash one copy per hub, giving each
# hub its own CHANNEL (1-4).
#
# Ports: A = slide motor, B = turn motor, C = force sensor.
# Broadcasts (seq, hub_ms, slide_angle, turn_angle, force) as fast as the
# loop runs; the BLE stack decides how often it actually goes on air.

from pybricks.hubs import PrimeHub
from pybricks.pupdevices import Motor, ForceSensor
from pybricks.parameters import Port
from pybricks.tools import wait, StopWatch

CHANNEL = 1  # change per hub: 1, 2, 3, 4

hub = PrimeHub(broadcast_channel=CHANNEL)
slide = Motor(Port.A)
turn = Motor(Port.B)
force = ForceSensor(Port.C)

slide.reset_angle(0)
turn.reset_angle(0)

clock = StopWatch()
seq = 0

while True:
    # Keep seq and time inside int16 so each value takes 3 bytes on air.
    seq = (seq + 1) % 30000
    hub.ble.broadcast(
        (
            seq,
            clock.time() % 30000,
            slide.angle(),
            turn.angle(),
            int(force.force()),
        )
    )
    wait(10)
