"""Generate the workshop Brazil flag pattern as a JSON example."""

import time

from generate_v0_example import generate_example
from constants import MAX_COLOR_VAL, TIME_LIMIT
from led_matrix import LEDMatrix
from with_neopixel import with_neopixel


def is_in_circle(x, y):
    return 0.04 <= (x - 0.5) ** 2 + (y - 0.5) ** 2 <= 0.15


def is_in_center(x, y):
    return (x - 0.5) ** 2 + (y - 0.5) ** 2 <= 0.04


@with_neopixel
def brazil(pixels, time_limit=TIME_LIMIT):
    green = (MAX_COLOR_VAL, 0, 0)
    blue = (0, 0, MAX_COLOR_VAL)
    yellow = (MAX_COLOR_VAL, MAX_COLOR_VAL, 0)
    matrix = LEDMatrix(pixels=pixels)
    start = time.time()
    while True:
        for led_idx, (x, y) in matrix.mapping.items():
            if is_in_circle(x, y):
                pixels[led_idx] = yellow
            elif is_in_center(x, y):
                pixels[led_idx] = blue
            else:
                pixels[led_idx] = green
        pixels.show()
        time.sleep(1)
        if time.time() - start >= time_limit * 60:
            break


if __name__ == "__main__":
    generate_example(brazil, "brazil", duration=30, fps=1)
