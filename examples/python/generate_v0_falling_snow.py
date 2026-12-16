"""Generate the workshop falling snow challenge as a JSON example."""

import random
import time

from generate_v0_example import generate_example
from constants import MAX_COLOR_VAL, TIME_LIMIT
from led_matrix import LEDMatrix
from with_neopixel import with_neopixel


STEP_SIZE = 0.01


class Snowflake:
    def __init__(self):
        self.x = random.random()
        self.y = 0

    def fall(self):
        self.y += STEP_SIZE


def fade(green, red, blue, decay=8):
    return (max(green - decay, 0), max(red - decay, 0), max(blue - decay, 0))


@with_neopixel
def falling_snow(pixels, time_limit=TIME_LIMIT):
    start = time.time()
    matrix = LEDMatrix(pixels=pixels)
    flakes = [Snowflake() for _ in range(5)]
    while True:
        to_remove = set()
        pixels[:] = [fade(green, red, blue) for green, red, blue in pixels]
        for index, flake in enumerate(flakes):
            flake.fall()
            matrix.set_pixel(flake.x, flake.y, (MAX_COLOR_VAL, MAX_COLOR_VAL, MAX_COLOR_VAL))
            if flake.y >= 1:
                to_remove.add(index)
        pixels.show()
        flakes = [flake for index, flake in enumerate(flakes) if index not in to_remove]
        if random.random() > 0.65:
            flakes.append(Snowflake())
        time.sleep(0.06)
        if time.time() - start > time_limit * 60:
            break


if __name__ == "__main__":
    # The source updates every 0.06 seconds, or about 16.7 fps.
    generate_example(falling_snow, "falling_snow", fps=17)
