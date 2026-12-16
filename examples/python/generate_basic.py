"""Generate the simple red/green format example."""

import json
from pathlib import Path


PIXEL_COUNT = 250
FPS = 1
DURATION_SECONDS = 30
OUTPUT = Path(__file__).resolve().parents[2] / "web/src/examples/basic.json"


def main():
    colors = [(255, 0, 0), (0, 255, 0)]
    frames = [
        [colors[frame_index % len(colors)]] * PIXEL_COUNT
        for frame_index in range(FPS * DURATION_SECONDS)
    ]
    animation = {"version": 1, "fps": FPS, "frames": frames}
    OUTPUT.write_text(json.dumps(animation, separators=(",", ":")) + "\n")
    print(f"Wrote {len(frames)} frames to {OUTPUT}")


if __name__ == "__main__":
    main()
