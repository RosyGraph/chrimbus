"""Generate the v0 rotating star challenge as a JSON example."""

import math
import time

from generate_v0_example import generate_example
from constants import MAX_COLOR_VAL, TIME_LIMIT
from led_matrix import LEDMatrix
from with_neopixel import with_neopixel


@with_neopixel
def star(pixels, time_limit=TIME_LIMIT):
    matrix = LEDMatrix(pixels=pixels)
    start = time.time()
    radius = 0.5 * math.sqrt((5 - 2 * math.sqrt(5)) / 5)
    inflections = [index * math.pi * 2 / 10 for index in range(10)]
    points = [angle for i, angle in enumerate(inflections) if i % 2 == 0]
    valleys = [angle for i, angle in enumerate(inflections) if i % 2 == 1]
    points_with_wrap = points + [math.pi * 2]
    offset_angles = [index * math.pi * 2 / 499 for index in range(500)]
    frame = 0
    while True:
        pixels[:] = [(0, 0, 0) for _ in pixels]
        for led_idx, (x, y) in matrix.mapping.items():
            x_shifted, y_shifted = x - 0.5, y - 0.5
            radial_distance = math.hypot(x_shifted, y_shifted)
            theta = (math.atan2(y_shifted, x_shifted) + offset_angles[frame]) % (math.pi * 2)
            for point_idx in range(len(points)):
                if (
                    points[point_idx] <= theta <= valleys[point_idx]
                    and radial_distance
                    <= radius / math.cos(points[(point_idx + 1) % len(points)] - theta)
                ):
                    pixels[led_idx] = (MAX_COLOR_VAL, MAX_COLOR_VAL, 50)
            for valley_idx in range(len(valleys)):
                if (
                    valleys[valley_idx] <= theta <= points_with_wrap[valley_idx + 1]
                    and radial_distance
                    <= radius / math.cos(theta - points_with_wrap[valley_idx])
                ):
                    pixels[led_idx] = (MAX_COLOR_VAL, MAX_COLOR_VAL, 50)
        frame = (frame + 1) % len(offset_angles)
        pixels.show()
        time.sleep(0.1)
        if time.time() - start >= time_limit * 60:
            return


if __name__ == "__main__":
    generate_example(star, "04_star", fps=10)
