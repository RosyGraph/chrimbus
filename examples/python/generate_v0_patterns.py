"""Generate JSON animations for v0 patterns that use pixel indices only."""

import json
import random
from pathlib import Path


PIXEL_COUNT = 250
OUTPUT_DIR = Path(__file__).resolve().parents[2] / "web/src/examples"


def rgb_from_v0_grb(color):
    green, red, blue = color
    return red, green, blue


def convert_frame(frame):
    return [rgb_from_v0_grb(color) for color in frame]


def solid_frame(color):
    return [color] * PIXEL_COUNT


def write_animation(name, fps, frames):
    animation = {
        "version": 1,
        "fps": fps,
        "frames": [convert_frame(frame) for frame in frames],
    }
    path = OUTPUT_DIR / f"v0-{name}.json"
    path.write_text(json.dumps(animation, separators=(",", ":")) + "\n")
    print(f"Wrote {len(frames)} frames to {path}")


def candy_cane():
    red = (0, 255, 0)
    pale = (155, 255, 155)
    frames = []
    for red_first in (True, False):
        frame = []
        for index in range(PIXEL_COUNT):
            is_red = (index % 2 == 1) == red_first
            frame.append(red if is_red else pale)
        frames.append(frame)
    return 1, frames


def carnival():
    palette = [
        (0, 0, 255),
        (127, 0, 255),
        (255, 0, 255),
        (255, 0, 0),
        (255, 127, 0),
        (0, 255, 0),
        (0, 255, 127),
        (0, 0, 255),
        (127, 0, 255),
        (255, 0, 0),
        (255, 127, 0),
        (0, 255, 0),
        (0, 255, 127),
    ]
    frames = []
    for start in range(len(palette)):
        frames.append(
            [palette[(index - start) % len(palette)] for index in range(PIXEL_COUNT)]
        )
    return 2, frames


def chrimbus():
    red = (0, 255, 0)
    green = (255, 0, 0)
    frames = []
    for red_first in (True, False):
        frames.append(
            [
                red if ((index % 2 == 1) == red_first) else green
                for index in range(PIXEL_COUNT)
            ]
        )
    return 1, frames


def rotate_right(pixels):
    return pixels[-1:] + pixels[:-1]


def rotate_left(pixels):
    return pixels[1:] + pixels[:1]


def squirming_snakes():
    rng = random.Random(2024)
    movements = (-3, -5, 3, 5, 8, 10)
    light_blue = (105, 105, 255)
    light_pink = (155, 255, 155)
    pixels = [light_blue] * PIXEL_COUNT
    snake_length = 7
    pixels[:snake_length] = [light_pink] * snake_length
    halfway = PIXEL_COUNT // 2
    pixels[halfway : halfway + snake_length] = [light_pink] * snake_length
    frames = [pixels.copy()]
    target_frames = 600
    while len(frames) < target_frames:
        movement = rng.choice(movements)
        for _ in range(abs(movement)):
            pixels = rotate_left(pixels) if movement < 0 else rotate_right(pixels)
            frames.append(pixels.copy())
            if len(frames) == target_frames:
                break
    return 33, frames


def improved_random_p():
    rng = random.Random(2025)
    pixels = [(0, 0, 0)] * PIXEL_COUNT
    frames = []
    minimum = PIXEL_COUNT // 3
    maximum = minimum * 2
    for _ in range(300):
        count = rng.randint(minimum, maximum)
        for index in rng.sample(range(PIXEL_COUNT), count):
            color = list(pixels[index])
            channel = rng.randrange(3)
            color[channel] = max(
                0,
                min(255, color[channel] + rng.choice((0, 0, 0, -1, 1))),
            )
            pixels[index] = tuple(color)
        frames.append(pixels.copy())
    return 10, frames


def mexico():
    rng = random.Random(2026)
    white = (255, 255, 255)
    green = (255, 0, 0)
    red = (0, 255, 0)
    frames = []
    for _ in range(100):
        frame = []
        for _ in range(PIXEL_COUNT):
            chance = rng.random()
            if chance < 0.1:
                frame.append(green)
            elif chance < 0.2:
                frame.append(red)
            else:
                frame.append(white)
        frames.append(frame)
    return 3, frames


def mono_rainbow():
    # v0 stores channels in GRB order and cycles blue -> green -> red -> blue.
    color = [0, 0, 255]
    current = 2
    frames = []
    for _ in range(3):
        following = (current + 1) % 3
        for _ in range(255):
            color[following] += 1
            frames.append(solid_frame(tuple(color)))
        for _ in range(255):
            color[current] -= 1
            frames.append(solid_frame(tuple(color)))
        current = following
    return 60, frames


class V0RainbowColor:
    def __init__(self):
        self.green = 255
        self.red = 0
        self.blue = 0
        self.color_loop = ("green", "red", "blue")
        self.current_index = 0

    def state(self):
        return self.green, self.red, self.blue, self.current_index

    def step(self):
        current = self.color_loop[self.current_index]
        next_index = (self.current_index + 1) % len(self.color_loop)
        following = self.color_loop[next_index]
        current_value = getattr(self, current)
        following_value = getattr(self, following)

        if current_value == 0:
            self.current_index = next_index
            next_name = self.color_loop[(self.current_index + 1) % 3]
            setattr(self, next_name, 1)
        elif current_value > following_value:
            setattr(self, following, following_value + 1)
        elif following_value == 255:
            setattr(self, current, current_value - 1)

        return self.green, self.red, self.blue


def rainbow():
    colors = [V0RainbowColor() for _ in range(PIXEL_COUNT)]
    for index, color in enumerate(colors):
        for _ in range(index * 2):
            color.step()

    frames = []
    # The v0 iterator can settle into a non-cycling state, so save a finite
    # ten-second sample rather than trying to detect a loop that never occurs.
    for _ in range(600):
        frames.append([color.step() for color in colors])
    return 60, frames


def randomly_shift_color(color, rng):
    shifted = list(color)
    channel = rng.randrange(3)
    shifted[channel] = (shifted[channel] + rng.choice((1, 0, -1))) % 255
    return tuple(shifted)


def random_p():
    rng = random.Random(2027)
    pixels = [(0, 0, 0)] * PIXEL_COUNT
    frames = []
    for _ in range(300):
        pixels = [randomly_shift_color(color, rng) for color in pixels]
        frames.append(pixels.copy())
    return 10, frames


def rg_chase():
    red = (0, 255, 0)
    green = (255, 0, 0)
    pixels = [red if index % 20 < 10 else green for index in range(PIXEL_COUNT)]
    frames = []
    for _ in range(20):
        frames.append(pixels.copy())
        pixels = rotate_right(pixels)
    return 30, frames


def solid_red():
    return 1, [solid_frame((0, 255, 0))]


def strobe():
    # The v0 function omitted show(); this preserves its apparent per-pixel scan intent.
    colors = ((0, 255, 0), (0, 0, 255), (255, 0, 0))
    pixels = [colors[2]] * PIXEL_COUNT
    frames = [pixels.copy()]
    for color in colors:
        for index in range(PIXEL_COUNT):
            pixels[index] = color
            frames.append(pixels.copy())
    return 30, frames


def twinkly_snow():
    rng = random.Random(2028)
    white = (255, 255, 255)
    light_blue = (105, 105, 255)
    frames = []
    for _ in range(100):
        frames.append(
            [light_blue if rng.random() > 0.2 else white for _ in range(PIXEL_COUNT)]
        )
    return 5, frames


def white():
    return 1, [solid_frame((255, 255, 255))]


PATTERNS = {
    "candy_cane": candy_cane,
    "carnival": carnival,
    "chrimbus": chrimbus,
    "squirming_snakes": squirming_snakes,
    "improved_random_p": improved_random_p,
    "mexico": mexico,
    "mono_rainbow": mono_rainbow,
    "rainbow": rainbow,
    "random_p": random_p,
    "rg_chase": rg_chase,
    "solid_red": solid_red,
    "strobe": strobe,
    "twinkly_snow": twinkly_snow,
    "white": white,
}


def main():
    for name, pattern in PATTERNS.items():
        fps, frames = pattern()
        write_animation(name, fps, frames)


if __name__ == "__main__":
    main()
