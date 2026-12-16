"""Generate the v0 triangle challenge as a current-format JSON example."""

import math
import time

from generate_v0_example import generate_example
from constants import MAX_COLOR_VAL, TIME_LIMIT
from led_matrix import LEDMatrix
from with_neopixel import with_neopixel


def is_in_triangle(x, y, angle):
    x -= 0.5
    y -= 0.55
    x_rotated = x * math.cos(angle) - y * math.sin(angle)
    y_rotated = x * math.sin(angle) + y * math.cos(angle)
    root_three = math.sqrt(3)
    return max(
        2 * y_rotated,
        -y_rotated + x_rotated * root_three,
        -y_rotated - x_rotated * root_three,
    ) < 0.5


@with_neopixel
def triangle(pixels, time_limit=TIME_LIMIT):
    matrix = LEDMatrix(pixels=pixels)
    start = time.time()
    steps = [math.atan(-1 + 2 * index / 499) * 8 for index in range(500)]
    while True:
        for step in steps:
            for led_idx, (x, y) in matrix.mapping.items():
                if is_in_triangle(x, y, step):
                    green = int(max(min(MAX_COLOR_VAL, MAX_COLOR_VAL - 20 * step), 0) / 1.5)
                    pixels[led_idx] = (MAX_COLOR_VAL, green, green)
                else:
                    pixels[led_idx] = (0, 0, 0)
            pixels.show()
            time.sleep(0.02)
        steps.reverse()
        if time.time() - start >= time_limit * 60:
            break


if __name__ == "__main__":
    generate_example(triangle, "02_triangle", fps=50)
