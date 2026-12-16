"""Generate the v0 blue_to_white animation as a current-format JSON example."""

from generate_v0_example import generate_example

import math
import time

from constants import MAX_COLOR_VAL, TIME_LIMIT
from led_matrix import LEDMatrix
from with_neopixel import with_neopixel


@with_neopixel
def blue_to_white(pixels, time_limit=TIME_LIMIT):
    start = time.time()
    matrix = LEDMatrix(pixels=pixels)
    center = (matrix.width / 2, matrix.height / 2)
    r_max = math.sqrt((matrix.width / 2) ** 2 + (matrix.height / 2) ** 2)

    while True:
        for i, (x, y) in matrix.mapping.items():
            r = math.sqrt((x - center[0]) ** 2 + (y - center[1]) ** 2) / r_max
            time_factor = (math.sin(time.time()) + 1) / 2
            blue_intensity = max(
                MAX_COLOR_VAL // 2, int(MAX_COLOR_VAL * (1 - r) * time_factor)
            )
            red_intensity = int(MAX_COLOR_VAL * r * time_factor)
            green_intensity = int(MAX_COLOR_VAL * r * time_factor)
            pixels[i] = (red_intensity, green_intensity, blue_intensity)
        pixels.show()
        time.sleep(0.01)

        elapsed = time.time() - start
        if elapsed > time_limit * 60:
            break


if __name__ == "__main__":
    generate_example(blue_to_white, "blue_to_white", capture_mode="show")
