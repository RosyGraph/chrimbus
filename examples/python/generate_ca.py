import json
from pathlib import Path


PIXEL_COUNT = 250
FPS = 12
GENERATION_COUNT = PIXEL_COUNT
INTERMEDIATE_FRAMES = 4
P = (160, 0, 255)
D = (0, 0, 0)
OUTPUT = Path(__file__).resolve().parents[2] / "web/src/examples/traveling-ca.json"


def next_generation(cells):
    return [cells[-1], *cells[:-1]]


def interpolate_frame(start, end, fraction):
    return [
        tuple(round(a + (b - a) * fraction) for a, b in zip(start_pixel, end_pixel))
        for start_pixel, end_pixel in zip(start, end)
    ]


def main():
    cells = [D] * PIXEL_COUNT
    cells[PIXEL_COUNT // 2] = P
    frames = []

    for _ in range(GENERATION_COUNT):
        next_cells = next_generation(cells)
        for step in range(INTERMEDIATE_FRAMES + 1):
            fraction = step / (INTERMEDIATE_FRAMES + 1)
            frames.append(interpolate_frame(cells, next_cells, fraction))
        cells = next_cells

    animation = {"version": 1, "fps": FPS, "frames": frames}
    OUTPUT.write_text(json.dumps(animation, separators=(",", ":")) + "\n")
    print(f"Wrote {len(frames)} frames for {GENERATION_COUNT} traveling CA generations to {OUTPUT}")


if __name__ == "__main__":
    main()
