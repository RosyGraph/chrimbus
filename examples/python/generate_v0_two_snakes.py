"""Generate the workshop two snakes pattern as a JSON example."""

import random
import time

from generate_v0_example import generate_example
from constants import MAX_COLOR_VAL, TIME_LIMIT
from math_helpers import rotate
from with_neopixel import with_neopixel


@with_neopixel
def two_snakes(pixels, time_limit=TIME_LIMIT):
    start = time.time()
    movement_choices = [-3, -5, 3, 5, 8, 10]
    light_blue = (MAX_COLOR_VAL - 150, MAX_COLOR_VAL - 150, MAX_COLOR_VAL)
    light_pink = (MAX_COLOR_VAL - 100, MAX_COLOR_VAL, MAX_COLOR_VAL - 100)
    snake_len = 7
    pixels.fill(light_blue)
    pixels[:snake_len] = [light_pink] * snake_len
    halfway = len(pixels) // 2
    pixels[halfway : halfway + snake_len] = [light_pink] * snake_len
    pixels.show()
    while True:
        next_move = random.choice(movement_choices)
        for _ in range(abs(next_move)):
            pixels[:] = rotate(pixels, reverse=next_move < 0)
            pixels.show()
            time.sleep(0.03)
        if time.time() - start > time_limit * 60:
            break


if __name__ == "__main__":
    # The 0.03 second source updates are sampled every other frame.
    generate_example(two_snakes, "two_snakes", fps=17)
