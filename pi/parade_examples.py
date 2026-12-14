"""Play each JSON animation example once, in filename order."""

import time
from pathlib import Path

import board
import neopixel

from play_animation import PIXEL_BRIGHTNESS, PIXEL_COUNT, load_animation


EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "web/src/examples"


def main():
    examples = sorted(EXAMPLES_DIR.glob("*.json"))
    if not examples:
        raise FileNotFoundError(f"no JSON examples found in {EXAMPLES_DIR}")

    pixels = neopixel.NeoPixel(
        board.D18,
        PIXEL_COUNT,
        brightness=PIXEL_BRIGHTNESS,
        auto_write=False,
        pixel_order=neopixel.RGB,
    )

    try:
        for example in examples:
            print(f"Playing {example.name}", flush=True)
            fps, frames = load_animation(example)
            frame_delay = 1 / fps
            for frame in frames:
                pixels[:] = [tuple(pixel) for pixel in frame]
                pixels.show()
                time.sleep(frame_delay)
    finally:
        pixels.fill((0, 0, 0))
        pixels.show()


if __name__ == "__main__":
    main()
