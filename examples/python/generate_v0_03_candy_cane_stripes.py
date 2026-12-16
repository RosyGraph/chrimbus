"""Generate the v0 candy cane stripes challenge as a JSON example."""

import time

from generate_v0_example import generate_example
from constants import MAX_COLOR_VAL, TIME_LIMIT
from led_matrix import LEDMatrix
from with_neopixel import with_neopixel


@with_neopixel
def candy_cane_stripes(pixels, time_limit=TIME_LIMIT):
    red = (0, MAX_COLOR_VAL, 0)
    matrix = LEDMatrix(pixels=pixels)
    start = time.time()
    grid_d = 7
    spacing = 1 / (grid_d - 1)
    color_space = [
        index * MAX_COLOR_VAL / (MAX_COLOR_VAL - 1) for index in range(MAX_COLOR_VAL)
    ]
    color_space += list(reversed(color_space))
    offsets = [offset * spacing for offset in range(-grid_d, grid_d, 2)]
    while True:
        for frame in color_space:
            pixels[:] = [
                (MAX_COLOR_VAL, MAX_COLOR_VAL - int(frame), MAX_COLOR_VAL - int(frame))
                for _ in pixels
            ]
            for led_idx, (x, y) in matrix.mapping.items():
                if any(x - offset < y and x - offset > y - spacing for offset in offsets):
                    pixels[led_idx] = red
            pixels.show()
            time.sleep(0.01)
            if time.time() - start >= time_limit * 60:
                return


if __name__ == "__main__":
    # Sampling every other 100 fps source update produces a 50 fps animation.
    generate_example(candy_cane_stripes, "03_candy_cane_stripes", fps=50)
