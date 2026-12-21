"""Render the classic spinning ASCII torus into the LED display geometry."""

import json
import math
from pathlib import Path

NUM_LIGHTS = 250
FPS = 25
FRAME_COUNT = 314
SCREEN_WIDTH = 80
SCREEN_HEIGHT = 60
SCALE_X = 42
SCALE_Y = 32
ANGLE_STEPS_TUBE = 314
ANGLE_STEPS_RING = 90
ASCII_SHADES = ".,-~:;=!*#$@"
COLOR_SHADES = [
    [18, 0, 35],
    [35, 0, 70],
    [58, 0, 105],
    [88, 0, 145],
    [128, 0, 175],
    [175, 0, 180],
    [215, 15, 145],
    [245, 35, 95],
    [255, 75, 45],
    [255, 125, 20],
    [255, 185, 35],
    [255, 245, 180],
]


def render_ascii_frame(angle_a, angle_b):
    depth_buffer = [0.0] * (SCREEN_WIDTH * SCREEN_HEIGHT)
    shade_buffer = [-1.0] * (SCREEN_WIDTH * SCREEN_HEIGHT)
    sin_a, cos_a = math.sin(angle_a), math.cos(angle_a)
    sin_b, cos_b = math.sin(angle_b), math.cos(angle_b)

    # This is the classic donut.c surface sampler, projected into a fixed grid.
    for ring_step in range(ANGLE_STEPS_RING):
        ring_angle = ring_step * (2 * math.pi / ANGLE_STEPS_RING)
        sin_ring, cos_ring = math.sin(ring_angle), math.cos(ring_angle)
        h = cos_ring + 2

        for tube_step in range(ANGLE_STEPS_TUBE):
            tube_angle = tube_step * (2 * math.pi / ANGLE_STEPS_TUBE)
            sin_tube, cos_tube = math.sin(tube_angle), math.cos(tube_angle)
            depth = 1 / (sin_tube * h * sin_a + sin_ring * cos_a + 5)
            rotated_y = sin_tube * h * cos_a - sin_ring * sin_a

            screen_x = int(
                SCREEN_WIDTH / 2
                + SCALE_X * depth * (cos_tube * h * cos_b - rotated_y * sin_b)
            )
            screen_y = int(
                SCREEN_HEIGHT / 2
                + SCALE_Y * depth * (cos_tube * h * sin_b + rotated_y * cos_b)
            )

            if not (0 <= screen_x < SCREEN_WIDTH and 0 <= screen_y < SCREEN_HEIGHT):
                continue

            buffer_index = screen_x + SCREEN_WIDTH * screen_y
            if depth <= depth_buffer[buffer_index]:
                continue

            luminance = 8 * (
                (sin_ring * sin_a - sin_tube * cos_ring * cos_a) * cos_b
                - sin_tube * cos_ring * sin_a
                - sin_ring * cos_a
                - cos_tube * cos_ring * sin_b
            )
            shade = max(0.0, min(len(ASCII_SHADES) - 1.0, luminance))
            depth_buffer[buffer_index] = depth
            shade_buffer[buffer_index] = shade

    return shade_buffer


def color_for_shade(shade):
    if shade < 0:
        return (0.0, 0.0, 0.0)

    lower = int(shade)
    upper = min(lower + 1, len(COLOR_SHADES) - 1)
    fraction = shade - lower
    return tuple(
        COLOR_SHADES[lower][channel] * (1 - fraction)
        + COLOR_SHADES[upper][channel] * fraction
        for channel in range(3)
    )


def sample_color(shade_buffer, x, y):
    screen_x = x * (SCREEN_WIDTH - 1)
    screen_y = y * (SCREEN_HEIGHT - 1)
    x0, y0 = int(screen_x), int(screen_y)
    x1 = min(x0 + 1, SCREEN_WIDTH - 1)
    y1 = min(y0 + 1, SCREEN_HEIGHT - 1)
    tx, ty = screen_x - x0, screen_y - y0

    samples = (
        (x0, y0, (1 - tx) * (1 - ty)),
        (x1, y0, tx * (1 - ty)),
        (x0, y1, (1 - tx) * ty),
        (x1, y1, tx * ty),
    )
    color = [0.0, 0.0, 0.0]
    for sample_x, sample_y, weight in samples:
        shade = shade_buffer[sample_x + SCREEN_WIDTH * sample_y]
        sample_color = color_for_shade(shade)
        for channel in range(3):
            color[channel] += sample_color[channel] * weight
    return [round(value) for value in color]


def torus():
    mapping_path = Path(__file__).resolve().parents[2] / "geometry" / "geometry.json"
    with mapping_path.open() as f:
        mapping = {int(k): v for k, v in json.load(f)["pixels"].items()}

    frames = []
    for t in range(FRAME_COUNT):
        cycle_position = t / FRAME_COUNT
        angle_a = 4 * math.pi * cycle_position
        angle_b = 2 * math.pi * cycle_position
        shade_buffer = render_ascii_frame(angle_a, angle_b)
        frame = [[0, 0, 0] for _ in range(NUM_LIGHTS)]
        for led_index, (x, y) in mapping.items():
            frame[led_index] = sample_color(shade_buffer, x, y)
        frames.append(frame)

    return {"version": 1, "fps": FPS, "frames": frames}


if __name__ == "__main__":
    print(json.dumps(torus(), indent=2))
