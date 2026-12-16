"""Generate the workshop radial sweep challenge as a JSON example."""

import math
import time

from generate_v0_example import generate_example
from constants import MAX_COLOR_VAL, TIME_LIMIT
from led_matrix import LEDMatrix
from with_neopixel import with_neopixel


@with_neopixel
def radial_sweep(pixels, time_limit=TIME_LIMIT):
    start = time.time()
    matrix = LEDMatrix(pixels=pixels)
    sweep_positions = [index * 2 * math.pi / 199 for index in range(200)]
    while True:
        for position in sweep_positions:
            for led_idx, (x, y) in matrix.mapping.items():
                x_shifted, y_shifted = x - 0.5, y - 0.5
                theta = math.atan2(y_shifted, x_shifted) % (math.pi * 2)
                radial_distance = math.hypot(x_shifted, y_shifted)
                if radial_distance > 0.5:
                    continue
                if position < theta < position + 0.1:
                    pixels[led_idx] = (MAX_COLOR_VAL, MAX_COLOR_VAL, MAX_COLOR_VAL)
                else:
                    green, red, blue = pixels[led_idx]
                    pixels[led_idx] = (
                        max(0, green - 5), max(0, red - 5), max(0, blue - 5)
                    )
            pixels.show()
            time.sleep(0.01)
        if time.time() - start > time_limit * 60:
            break


if __name__ == "__main__":
    # Sampling every fourth 100 fps source update produces a 25 fps animation.
    generate_example(radial_sweep, "radial_sweep", fps=25)
