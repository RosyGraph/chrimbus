import math
import json
from pathlib import Path

NUM_LIGHTS = 250
FPS = 25
NUM_RECT_SIZES = 3
NUM_SWEEP_STEPS = 10

def spiral_in_out():
    frames = []
    empty_frame = [[0, 0, 0] for _ in range(NUM_LIGHTS)]
    mapping_path = Path(__file__).resolve().parents[2] / "geometry" / "geometry.json"
    with mapping_path.open() as f:
        mapping = {int(k): v for k, v in json.load(f)["pixels"].items()}

    colors = [
        [255, 70, 0],    # orange
        [0, 220, 255],   # cyan
        [255, 0, 200],   # magenta
        [80, 255, 0],    # lime
        [0, 50, 255],    # blue
        [0, 0, 0],       # black wipe
    ]
    for color in colors:
        for size_step in range(1, NUM_RECT_SIZES + 1):
            half_extent = 0.5 * size_step / NUM_RECT_SIZES
            for t in range(NUM_SWEEP_STEPS):
                sweep_angle = 2 * math.pi * (t + 1) / NUM_SWEEP_STEPS
                prev_frame = frames[-1] if frames else empty_frame
                frame = prev_frame.copy()
                for i, (x, y) in mapping.items():
                    dx = x - 0.5
                    dy = y - 0.5
                    angle = math.atan2(dy, dx) % (2 * math.pi)
                    inside_rectangle = abs(dx) <= half_extent and abs(dy) <= half_extent
                    if inside_rectangle and angle <= sweep_angle:
                        frame[i] = color
                frames.append(frame)

    return {"version": 1, "fps": FPS, "frames": frames}

if __name__ == "__main__":
    print(json.dumps(spiral_in_out(), indent=2))
