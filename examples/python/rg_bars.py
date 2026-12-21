import json
from pathlib import Path

NUM_LIGHTS = 250
FPS = 25
NUM_ROWS = 8
NUM_BAR_STEPS = 5

def rg_bars():
    frames = []
    empty_frame = [[0, 0, 0] for _ in range(NUM_LIGHTS)]
    mapping_path = Path(__file__).resolve().parents[2] / "geometry" / "geometry.json"
    with mapping_path.open() as f:
        mapping = {int(k): v for k, v in json.load(f)["pixels"].items()}

    for color in [[255, 0, 0], [0, 255, 0], [0, 0, 0]]:
        for row in range(NUM_ROWS):
            min_y = row / NUM_ROWS
            max_y = (row + 1) / NUM_ROWS
            for t in range(NUM_BAR_STEPS):
                max_x = (t + 1) / NUM_BAR_STEPS
                prev_frame = frames[-1] if frames else empty_frame
                frame = prev_frame.copy()
                for i, (x, y) in mapping.items():
                    in_row = min_y <= y < max_y or (row == NUM_ROWS - 1 and y == max_y)
                    if in_row and x <= max_x:
                        frame[i] = color
                frames.append(frame)

    return {"version": 1, "fps": FPS, "frames": frames}

if __name__ == "__main__":
    print(json.dumps(rg_bars(), indent=2))
