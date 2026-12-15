import json
from pathlib import Path


PIXEL_COUNT = 250
FPS = 12
GENERATION_COUNT = PIXEL_COUNT
INTERMEDIATE_FRAMES = 4
ALIVE_COLOR = (255, 210, 0)
BACKGROUND_COLOR = (255, 48, 0)
OUTPUT = Path(__file__).resolve().parents[2] / "web/src/examples/rule110.json"


def next_generation(cells):
    next_cells = []
    for index in range(len(cells)):
        left = cells[index - 1] if index > 0 else 0
        center = cells[index]
        right = cells[index + 1] if index + 1 < len(cells) else 0
        neighborhood = (left << 2) | (center << 1) | right
        next_cells.append((110 >> neighborhood) & 1)
    return next_cells


def color_frame(cells):
    return [ALIVE_COLOR if cell else BACKGROUND_COLOR for cell in cells]


def interpolate_frame(start, end, fraction):
    return [
        tuple(round(a + (b - a) * fraction) for a, b in zip(start_pixel, end_pixel))
        for start_pixel, end_pixel in zip(start, end)
    ]


def main():
    cells = [0] * PIXEL_COUNT
    cells[PIXEL_COUNT // 2] = 1
    frames = []

    for _ in range(GENERATION_COUNT):
        following = next_generation(cells)
        start_frame = color_frame(cells)
        end_frame = color_frame(following)
        for step in range(INTERMEDIATE_FRAMES + 1):
            fraction = step / (INTERMEDIATE_FRAMES + 1)
            frames.append(interpolate_frame(start_frame, end_frame, fraction))
        cells = following

    frames.append(color_frame(cells))
    frames.extend(frames[-2:0:-1])

    animation = {"version": 1, "fps": FPS, "frames": frames}
    OUTPUT.write_text(json.dumps(animation, separators=(",", ":")) + "\n")
    print(
        f"Wrote {len(frames)} frames for {GENERATION_COUNT} Rule 110 generations "
        f"and the return loop to {OUTPUT}"
    )


if __name__ == "__main__":
    main()
