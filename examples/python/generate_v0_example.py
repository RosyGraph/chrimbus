"""Shared frame-capture and JSON-writing helpers for the v0 examples.

Pattern implementations live in their own ``generate_v0_<pattern>.py`` files.
This module only provides frame capture and JSON serialization.
"""

import json
import os
import random
import sys
import tempfile
import time
import zlib
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
V0_SUPPORT = HERE / "v0_support"
PIXEL_COUNT = 250
FPS = 12
DURATION_SECONDS = 30

sys.path.insert(0, str(V0_SUPPORT))
import constants as v0_constants
import mocks as v0_mocks
import with_neopixel as v0_with_neopixel

v0_constants.NUM_LIGHTS = PIXEL_COUNT
v0_with_neopixel.NUM_LIGHTS = PIXEL_COUNT
v0_with_neopixel.neopixel = v0_mocks.MockNeoPixelModule()


class StopSampling(Exception):
    """End a legacy pattern after its sample duration."""


def write_animation(name, fps, frames):
    animation = {"version": 1, "fps": fps, "frames": frames}
    path = REPO_ROOT / "web/src/examples" / f"v0-{name}.json"
    path.write_text(json.dumps(animation, separators=(",", ":")) + "\n")
    print(f"Wrote {len(frames)} frames to {path.relative_to(REPO_ROOT)}")


def generate_example(pattern, name, *, capture_mode="show", duration=DURATION_SECONDS, fps=FPS):
    """Capture one imported v0 pattern function and write its v1 animation."""
    captured = []
    capture_times = []
    clock = [0.0]
    last_capture = [-1e9]
    shown = [0]
    interval = 1 / fps
    original_time, original_sleep = time.time, time.sleep
    original_show = v0_mocks.MockNeoPixel.show
    original_exit = v0_mocks.MockNeoPixel.__exit__
    original_fill = v0_mocks.MockNeoPixel.fill
    original_setitem = v0_mocks.MockNeoPixel.__setitem__

    def fake_time():
        if clock[0] > duration + 0.25:
            raise StopSampling()
        now = clock[0]
        clock[0] += 0.0001
        return now

    def fake_sleep(seconds):
        clock[0] += max(float(seconds), 0.0)

    def capture(pixels):
        shown[0] += 1
        if clock[0] - last_capture[0] >= interval - 1e-9:
            captured.append(list(pixels._pixels))
            capture_times.append(clock[0])
            last_capture[0] = clock[0]
        if shown[0] > 100_000:
            raise StopSampling()

    def no_clear_on_exit(self, exc_type, exc, tb):
        return False

    def fill_and_capture(self, color):
        original_fill(self, color)
        capture(self)

    def setitem_and_capture(self, index, color):
        original_setitem(self, index, color)
        capture(self)

    v0_mocks.MockNeoPixel._instance = None
    v0_mocks.MockNeoPixel.show = capture
    v0_mocks.MockNeoPixel.__exit__ = no_clear_on_exit
    if capture_mode == "fill":
        v0_mocks.MockNeoPixel.fill = fill_and_capture
    elif capture_mode == "set":
        v0_mocks.MockNeoPixel.__setitem__ = setitem_and_capture

    time.time, time.sleep = fake_time, fake_sleep
    random.seed(zlib.crc32(name.encode("utf-8")))
    try:
        mapping = json.loads((REPO_ROOT / "geometry/geometry.json").read_text())["pixels"]
        old_cwd = Path.cwd()
        with tempfile.TemporaryDirectory(prefix="chrimbus-animation-") as temp_dir:
            Path(temp_dir, "normalized_led_mapping.json").write_text(json.dumps(mapping))
            os.chdir(temp_dir)
            try:
                try:
                    pattern(time_limit=duration / 60)
                except StopSampling:
                    pass
            finally:
                os.chdir(old_cwd)
    finally:
        time.time, time.sleep = original_time, original_sleep
        v0_mocks.MockNeoPixel.show = original_show
        v0_mocks.MockNeoPixel.__exit__ = original_exit
        v0_mocks.MockNeoPixel.fill = original_fill
        v0_mocks.MockNeoPixel.__setitem__ = original_setitem

    if not captured:
        raise RuntimeError(f"{name} produced no frames")
    frames = [
        [[int(color[1]), int(color[0]), int(color[2])] for color in frame[:PIXEL_COUNT]]
        for frame in captured
    ]
    output_fps = fps
    if len(capture_times) > 1:
        elapsed = capture_times[-1] - capture_times[0]
        if elapsed > 0:
            observed_fps = int((len(capture_times) - 1) / elapsed)
            output_fps = max(1, min(fps, observed_fps))
    write_animation(name, output_fps, frames)
