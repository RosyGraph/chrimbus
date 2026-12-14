import colorsys
import json
from pathlib import Path


FPS = 24
CYCLE_SECONDS = 24
PIXEL_COUNT = 250
OUTPUT = Path(__file__).resolve().parents[2] / "web/src/examples/gamer-rainbow.json"


def main():
    frame_count = FPS * CYCLE_SECONDS
    frames = []

    for frame_index in range(frame_count):
        hue = frame_index / frame_count
        color = [
            round(channel * 255)
            for channel in colorsys.hsv_to_rgb(hue, 1.0, 1.0)
        ]
        frames.append([color] * PIXEL_COUNT)

    animation = {"version": 1, "fps": FPS, "frames": frames}
    OUTPUT.write_text(json.dumps(animation, separators=(",", ":")) + "\n")
    print(f"Wrote {frame_count} frames to {OUTPUT}")


if __name__ == "__main__":
    main()
