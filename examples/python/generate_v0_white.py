"""Generate the v0 white animation as a current-format JSON example."""

from generate_v0_example import generate_example

import time

from constants import MAX_COLOR_VAL, TIME_LIMIT
from with_neopixel import with_neopixel


@with_neopixel
def white(pixels, time_limit=TIME_LIMIT):
    start = time.time()
    value = int(MAX_COLOR_VAL)
    while True:
        pixels[:] = [(value, value, value)] * len(pixels)
        pixels.show()
        time.sleep(1)
        elapsed = time.time() - start
        if elapsed > time_limit * 60:
            break


if __name__ == "__main__":
    generate_example(white, "white", capture_mode="show", duration=30, fps=1)
