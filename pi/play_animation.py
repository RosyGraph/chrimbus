import argparse
import json
import time
from pathlib import Path

import board
import neopixel


PIXEL_COUNT = 250
PIXEL_BRIGHTNESS = 0.60


def validate_animation(animation):
    if not isinstance(animation, dict):
        raise ValueError("animation must be an object")
    if animation.get("version") != 1:
        raise ValueError("animation version must be 1")

    fps = animation.get("fps")
    if not isinstance(fps, int) or isinstance(fps, bool) or not 1 <= fps <= 60:
        raise ValueError("animation fps must be an integer from 1 to 60")

    frames = animation.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("animation must contain at least one frame")

    for frame_number, frame in enumerate(frames, start=1):
        if not isinstance(frame, list) or len(frame) != PIXEL_COUNT:
            raise ValueError(f"frame {frame_number} must contain {PIXEL_COUNT} pixels")
        for pixel_number, pixel in enumerate(frame, start=1):
            if (
                not isinstance(pixel, list)
                or len(pixel) != 3
                or any(
                    not isinstance(channel, int)
                    or isinstance(channel, bool)
                    or not 0 <= channel <= 255
                    for channel in pixel
                )
            ):
                raise ValueError(
                    f"pixel {pixel_number} in frame {frame_number} "
                    "must contain three integers from 0 to 255"
                )

    return fps, frames


def load_animation(path):
    with path.open() as animation_file:
        animation = json.load(animation_file)
    return validate_animation(animation)


def main():
    parser = argparse.ArgumentParser(description="Play a Chrimbus animation on the Pi")
    parser.add_argument("animation", type=Path, help="path to an animation JSON file")
    args = parser.parse_args()

    fps, frames = load_animation(args.animation)
    pixels = neopixel.NeoPixel(
        board.D18,
        PIXEL_COUNT,
        brightness=PIXEL_BRIGHTNESS,
        auto_write=False,
        pixel_order=neopixel.RGB,
    )
    frame_delay = 1 / fps

    try:
        while True:
            for frame in frames:
                pixels[:] = [tuple(pixel) for pixel in frame]
                pixels.show()
                time.sleep(frame_delay)
    finally:
        pixels.fill((0, 0, 0))
        pixels.show()


if __name__ == "__main__":
    main()
