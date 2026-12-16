"""Generate the v0 squirming snakes animation."""

import random

from generate_v0_example import write_animation


FPS = 33
DURATION_SECONDS = 30


def main():
    rng = random.Random(2024)
    blue_grb = (105, 105, 255)
    pink_grb = (155, 255, 155)
    pixels = [blue_grb] * 250
    pixels[:7] = [pink_grb] * 7
    pixels[125:132] = [pink_grb] * 7
    frames = [pixels.copy()]
    movements = (-3, -5, 3, 5, 8, 10)
    target_frames = FPS * DURATION_SECONDS
    while len(frames) < target_frames:
        movement = rng.choice(movements)
        for _ in range(abs(movement)):
            pixels = pixels[1:] + pixels[:1] if movement < 0 else pixels[-1:] + pixels[:-1]
            frames.append(pixels.copy())
            if len(frames) == target_frames:
                break
    rgb_frames = [[(g, r, b) for g, r, b in frame] for frame in frames]
    write_animation("squirming_snakes", FPS, rgb_frames)


if __name__ == "__main__":
    main()
