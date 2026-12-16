"""Generate the moving red/green chase example."""

import json
from pathlib import Path


PIXEL_COUNT = 250
FPS = 10
DURATION_SECONDS = 30
OUTPUT = Path(__file__).resolve().parents[2] / "web/src/examples/rgchase.json"


def main():
    red = (255, 0, 0)
    green = (0, 255, 0)
    stripe = [red] * 10 + [green] * 10
    frames = [
        [stripe[(pixel_index + frame_index) % len(stripe)] for pixel_index in range(PIXEL_COUNT)]
        for frame_index in range(FPS * DURATION_SECONDS)
    ]
    animation = {"version": 1, "fps": FPS, "frames": frames}
    OUTPUT.write_text(json.dumps(animation, separators=(",", ":")) + "\n")
    print(f"Wrote {len(frames)} frames to {OUTPUT}")


if __name__ == "__main__":
    main()
