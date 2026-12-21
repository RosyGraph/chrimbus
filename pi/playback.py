"""Owns playback commands, shared playback state, and the LED worker."""

import json
import queue
import threading
import time
from pathlib import Path

import board
import neopixel

from diagnostic import play_pixel_test
from play_animation import PIXEL_BRIGHTNESS, PIXEL_COUNT, validate_animation


EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "web/src/examples"
FALLBACK_EXAMPLE = "v0-twinkly_snow"
PLAYBACK_SHUTDOWN = object()
COMMANDS = queue.Queue(maxsize=1)
COMMAND_LOCK = threading.Lock()
STATE_LOCK = threading.Lock()
FALLBACK_SUPPRESSED = False
STATE = {
    "status": "idle",
    "current": None,
    "stop_event": None,
    "mode": None,
    "skip_generation": 0,
}
GAME_FRAME_LOCK = threading.Lock()
GAME_FRAME = [(0, 0, 0)] * PIXEL_COUNT


def set_game_frame(frame):
    """Publish one live game frame for the LED worker."""
    if len(frame) != PIXEL_COUNT:
        return
    with GAME_FRAME_LOCK:
        global GAME_FRAME
        GAME_FRAME = [tuple(pixel) for pixel in frame]


def enqueue_game():
    global FALLBACK_SUPPRESSED
    with COMMAND_LOCK:
        stop_event = threading.Event()
        with STATE_LOCK:
            event = STATE["stop_event"]
            if event is not None:
                event.set()
        try:
            COMMANDS.get_nowait()
        except queue.Empty:
            pass
        COMMANDS.put_nowait(("game", "pictionary", None, None, 1.0, stop_event))
        with STATE_LOCK:
            FALLBACK_SUPPRESSED = True
            STATE.update(status="queued", current="pictionary", stop_event=stop_event, mode="game")


def request_stop():
    global FALLBACK_SUPPRESSED
    with COMMAND_LOCK:
        try:
            COMMANDS.get_nowait()
        except queue.Empty:
            pass
        with STATE_LOCK:
            FALLBACK_SUPPRESSED = True
            event = STATE["stop_event"]
            was_queued = STATE["status"] == "queued"
            if event is not None:
                event.set()
            if event is None or was_queued:
                STATE.update(status="idle", current=None, stop_event=None, mode=None)
            else:
                STATE["status"] = "stopping"
            return STATE["status"]


def enqueue_pattern(name, fps, frames, brightness):
    global FALLBACK_SUPPRESSED
    with COMMAND_LOCK:
        stop_event = threading.Event()
        with STATE_LOCK:
            event = STATE["stop_event"]
            if event is not None:
                event.set()
        try:
            COMMANDS.get_nowait()
        except queue.Empty:
            pass
        COMMANDS.put_nowait(("pattern", name, fps, frames, brightness, stop_event))
        with STATE_LOCK:
            FALLBACK_SUPPRESSED = False
            STATE.update(status="queued", current=name, stop_event=stop_event, mode="pattern")


def enqueue_remote_pattern(fps, frames, is_enabled=lambda: True):
    global FALLBACK_SUPPRESSED
    with COMMAND_LOCK:
        with STATE_LOCK:
            if not is_enabled():
                return
            fallback_playing = STATE["mode"] == "fallback" and STATE["status"] in ("queued", "playing")
            if STATE["status"] != "idle" and not fallback_playing:
                return
            if STATE["mode"] == "fallback":
                event = STATE["stop_event"]
                if event is not None:
                    event.set()
                try:
                    COMMANDS.get_nowait()
                except queue.Empty:
                    pass
            stop_event = threading.Event()
            try:
                COMMANDS.put_nowait(
                    ("remote_pattern", "railway", fps, frames, PIXEL_BRIGHTNESS, stop_event)
                )
            except queue.Full:
                return
            FALLBACK_SUPPRESSED = False
            STATE.update(status="queued", current="railway", stop_event=stop_event, mode="remote")


def enqueue_fallback(is_enabled=lambda: True):
    with COMMAND_LOCK:
        with STATE_LOCK:
            if FALLBACK_SUPPRESSED or not is_enabled() or STATE["status"] != "idle":
                return
            example_path = EXAMPLES_DIR / f"{FALLBACK_EXAMPLE}.json"
            try:
                with example_path.open(encoding="utf-8") as animation_file:
                    animation = json.load(animation_file)
                fps, frames = validate_animation(animation)
            except (OSError, ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
                print(f"Could not load fallback animation {example_path.name}: {error}", flush=True)
                return
            stop_event = threading.Event()
            try:
                COMMANDS.put_nowait(
                    ("fallback", FALLBACK_EXAMPLE, fps, frames, PIXEL_BRIGHTNESS, stop_event)
                )
            except queue.Full:
                return
            STATE.update(
                status="queued",
                current=FALLBACK_EXAMPLE,
                stop_event=stop_event,
                mode="fallback",
            )


def resume_fallback(is_enabled=lambda: True):
    global FALLBACK_SUPPRESSED
    with STATE_LOCK:
        FALLBACK_SUPPRESSED = False
    enqueue_fallback(is_enabled)


def enqueue_diagnostic():
    global FALLBACK_SUPPRESSED
    with COMMAND_LOCK:
        stop_event = threading.Event()
        with STATE_LOCK:
            event = STATE["stop_event"]
            if event is not None:
                event.set()
        try:
            COMMANDS.get_nowait()
        except queue.Empty:
            pass
        COMMANDS.put_nowait(("diagnostic", "diagnostic", None, None, None, stop_event))
        with STATE_LOCK:
            FALLBACK_SUPPRESSED = False
            STATE.update(status="queued", current="diagnostic", stop_event=stop_event, mode="diagnostic")


def list_parade_examples():
    examples = sorted(EXAMPLES_DIR.glob("*.json"))
    if not examples:
        raise ValueError("no JSON examples found")
    return examples


def enqueue_parade(examples):
    global FALLBACK_SUPPRESSED
    with COMMAND_LOCK:
        stop_event = threading.Event()
        with STATE_LOCK:
            event = STATE["stop_event"]
            if event is not None:
                event.set()
        try:
            COMMANDS.get_nowait()
        except queue.Empty:
            pass
        COMMANDS.put_nowait(("parade", examples, None, None, None, stop_event))
        with STATE_LOCK:
            FALLBACK_SUPPRESSED = False
            STATE.update(status="queued", current="parade", stop_event=stop_event, mode="parade")


def request_skip():
    with STATE_LOCK:
        if STATE["status"] != "playing":
            return None
        if STATE["mode"] == "parade":
            STATE["skip_generation"] += 1
        elif STATE["mode"] == "remote":
            event = STATE["stop_event"]
            if event is None:
                return None
            event.set()
            STATE["status"] = "stopping"
        else:
            return None
        return STATE["current"]


def get_status():
    with STATE_LOCK:
        return {
            "status": STATE["status"],
            "current": STATE["current"],
            "mode": STATE["mode"],
        }


def is_idle_or_fallback(is_enabled):
    if not is_enabled():
        return False
    with STATE_LOCK:
        return STATE["status"] == "idle" or (
            STATE["mode"] == "fallback" and STATE["status"] in ("queued", "playing")
        )


def playback_worker():
    pixels = neopixel.NeoPixel(
        board.D18,
        PIXEL_COUNT,
        brightness=PIXEL_BRIGHTNESS,
        auto_write=False,
        pixel_order=neopixel.RGB,
    )
    try:
        while True:
            command = COMMANDS.get()
            if command is PLAYBACK_SHUTDOWN:
                break
            kind, name, fps, frames, brightness, stop_event = command
            if stop_event.is_set():
                continue
            if kind in ("pattern", "fallback", "remote_pattern"):
                pixels.brightness = brightness
            else:
                pixels.brightness = 1.0
            with STATE_LOCK:
                if STATE["stop_event"] is stop_event:
                    STATE.update(
                        status="diagnostic" if kind == "diagnostic" else "playing",
                        current="parade" if kind == "parade" else name,
                    )
            try:
                if kind == "diagnostic":
                    play_pixel_test(pixels, stop_event)
                elif kind == "parade":
                    while not stop_event.is_set():
                        for example_path in name:
                            if stop_event.is_set():
                                break
                            with STATE_LOCK:
                                skip_generation = STATE["skip_generation"]
                                if STATE["stop_event"] is stop_event:
                                    STATE["current"] = example_path.stem
                            try:
                                with example_path.open() as animation_file:
                                    animation = json.load(animation_file)
                                example_fps, example_frames = validate_animation(animation)
                            except (OSError, ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
                                print(f"Skipping invalid parade example {example_path.name}: {error}", flush=True)
                                continue
                            frame_period = 1 / example_fps
                            deadline = time.monotonic()
                            for frame in example_frames:
                                with STATE_LOCK:
                                    skip_requested = STATE["skip_generation"] != skip_generation
                                if stop_event.is_set() or skip_requested:
                                    break
                                pixels[:] = [tuple(pixel) for pixel in frame]
                                pixels.show()
                                deadline += frame_period
                                stop_event.wait(max(0, deadline - time.monotonic()))
                            del animation, example_frames
                            with STATE_LOCK:
                                skip_requested = STATE["skip_generation"] != skip_generation
                            if stop_event.is_set():
                                break
                            if skip_requested:
                                continue
                elif kind == "game":
                    while not stop_event.is_set():
                        with GAME_FRAME_LOCK:
                            frame = list(GAME_FRAME)
                        pixels[:] = frame
                        pixels.show()
                        stop_event.wait(0.08)
                elif kind == "remote_pattern":
                    frame_period = 1 / fps
                    deadline = time.monotonic()
                    for frame in frames:
                        if stop_event.is_set():
                            break
                        pixels[:] = [tuple(pixel) for pixel in frame]
                        pixels.show()
                        deadline += frame_period
                        stop_event.wait(max(0, deadline - time.monotonic()))
                else:
                    frame_period = 1 / fps
                    deadline = time.monotonic()
                    while not stop_event.is_set():
                        for frame in frames:
                            if stop_event.is_set():
                                break
                            pixels[:] = [tuple(pixel) for pixel in frame]
                            pixels.show()
                            deadline += frame_period
                            stop_event.wait(max(0, deadline - time.monotonic()))
                        if time.monotonic() - deadline > frame_period:
                            deadline = time.monotonic()
            finally:
                pixels.fill((0, 0, 0))
                pixels.show()
                with STATE_LOCK:
                    if STATE["stop_event"] is stop_event:
                        STATE.update(status="idle", current=None, stop_event=None, mode=None)
    finally:
        try:
            pixels.fill((0, 0, 0))
            pixels.show()
        finally:
            pixels.deinit()


def shutdown_playback(worker):
    request_stop()
    with COMMAND_LOCK:
        try:
            COMMANDS.get_nowait()
        except queue.Empty:
            pass
        COMMANDS.put_nowait(PLAYBACK_SHUTDOWN)
    if worker.is_alive():
        worker.join()
