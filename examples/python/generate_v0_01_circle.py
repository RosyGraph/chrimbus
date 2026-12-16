"""Generate the v0 circle challenge as a current-format JSON example."""

import time

from generate_v0_example import generate_example
from constants import MAX_COLOR_VAL, TIME_LIMIT
from led_matrix import LEDMatrix
from with_neopixel import with_neopixel


def get_pixel_intensity(x, y):
    radius = 0.35
    distance_squared = (x - 0.5) ** 2 + (y - 0.5) ** 2
    if distance_squared > radius**2:
        return (0, 0, 0)
    blue = int((radius**2 - distance_squared) * 2000)
    return (0, MAX_COLOR_VAL, blue)


@with_neopixel
def circle(pixels, time_limit=TIME_LIMIT):
    matrix = LEDMatrix(pixels=pixels)
    start = time.time()
    while True:
        for led_idx, (x, y) in matrix.mapping.items():
            pixels[led_idx] = get_pixel_intensity(x, y)
        pixels.show()
        time.sleep(1)
        if time.time() - start >= time_limit * 60:
            break


if __name__ == "__main__":
    generate_example(circle, "01_circle", duration=30, fps=1)
