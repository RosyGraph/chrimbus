import json
from pathlib import Path


PIXEL_COUNT = 250
FPS = 12
DURATION_SECONDS = 30
GENERATION_COUNT = FPS * DURATION_SECONDS
ALIVE_COLOR = [0, 160, 255]
OUTPUT = Path(__file__).resolve().parents[2] / "web/src/examples/rule30.json"


def next_generation(cells):
    next_cells = []
    for index in range(len(cells)):
        left = cells[index - 1] if index > 0 else 0
        center = cells[index]
        right = cells[index + 1] if index + 1 < len(cells) else 0
        neighborhood = (left << 2) | (center << 1) | right
        next_cells.append((30 >> neighborhood) & 1)
    return next_cells


def main():
    cells = [0] * PIXEL_COUNT
    cells[PIXEL_COUNT // 2] = 1
    frames = []

    for _ in range(GENERATION_COUNT):
        frames.append(
            [ALIVE_COLOR if cell else [0, 0, 0] for cell in cells]
        )
        cells = next_generation(cells)

    animation = {"version": 1, "fps": FPS, "frames": frames}
    OUTPUT.write_text(json.dumps(animation, separators=(",", ":")) + "\n")
    print(f"Wrote {GENERATION_COUNT} Rule 30 generations to {OUTPUT}")


if __name__ == "__main__":
    main()
