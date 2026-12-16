"""Generate the v0 solid_red animation as a current-format JSON example."""

from generate_v0_example import generate_example

import time

from constants import MAX_COLOR_VAL, TIME_LIMIT
from with_neopixel import with_neopixel



@with_neopixel
def solid_red(pixels, time_limit=TIME_LIMIT):
    start = time.time()
    while True:
        pixels.fill((0, MAX_COLOR_VAL, 0))
        pixels.show()
        time.sleep(1)
        if time.time() - start >= time_limit * 60:
            break


if __name__ == "__main__":
    generate_example(solid_red, "solid_red", duration=30, fps=1)
