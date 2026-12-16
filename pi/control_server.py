"""Authenticated HTTP control for a single, LED-owning playback worker."""

import hmac
import json
import os
import queue
import re
import signal
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import board
import neopixel

from diagnostic import play_pixel_test
from play_animation import PIXEL_BRIGHTNESS, PIXEL_COUNT, validate_animation
from railway_client import poll_forever


MAX_REQUEST_BYTES = 16_384
EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "web/src/examples"
REPORTS_FILE = Path(__file__).resolve().parent / "reports.txt"
FALLBACK_EXAMPLE = "v0-twinkly_snow"
PLAYBACK_SHUTDOWN = object()
COMMANDS = queue.Queue(maxsize=1)
COMMAND_LOCK = threading.Lock()
STATE_LOCK = threading.Lock()
REPORTS_LOCK = threading.Lock()
FALLBACK_SUPPRESSED = False
STATE = {
    "status": "idle",
    "current": None,
    "stop_event": None,
    "mode": None,
    "skip_generation": 0,
}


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


def operating_window_from_env():
    start_value = os.environ.get("CHRIMBUS_PI_START_TIME", "").strip()
    stop_value = os.environ.get("CHRIMBUS_PI_STOP_TIME", "").strip()
    if not start_value and not stop_value:
        return None
    if not start_value or not stop_value:
        raise ValueError("CHRIMBUS_PI_START_TIME and CHRIMBUS_PI_STOP_TIME must both be set")

    def parse_clock(name, value):
        match = re.fullmatch(r"([01][0-9]|2[0-3]):([0-5][0-9])", value)
        if match is None:
            raise ValueError(f"{name} must use 24-hour HH:MM format")
        return int(match.group(1)) * 60 + int(match.group(2))

    start = parse_clock("CHRIMBUS_PI_START_TIME", start_value)
    stop = parse_clock("CHRIMBUS_PI_STOP_TIME", stop_value)
    if start == stop:
        raise ValueError("CHRIMBUS_PI_START_TIME and CHRIMBUS_PI_STOP_TIME must differ")
    return start, stop


def operating_window_active(window):
    if window is None:
        return True
    start, stop = window
    now = datetime.now()
    current = now.hour * 60 + now.minute
    if start < stop:
        return start <= current < stop
    return current >= start or current < stop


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


def make_handler(api_token, is_enabled=lambda: True):
    class Handler(BaseHTTPRequestHandler):
        def _json(self, status, payload):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self):
            supplied = self.headers.get("Authorization", "")
            expected = f"Bearer {api_token}"
            if not hmac.compare_digest(supplied, expected):
                self._json(401, {"error": "unauthorized"})
                return False
            return True

        def do_GET(self):
            if self.path != "/status":
                self._json(404, {"error": "not found"})
                return
            if not self._authorized():
                return
            with STATE_LOCK:
                self._json(200, {"status": STATE["status"], "current": STATE["current"]})

        def do_POST(self):
            if self.path not in ("/pattern", "/stop", "/diagnostic", "/parade", "/skip", "/report"):
                self._json(404, {"error": "not found"})
                return
            if not self._authorized():
                return
            if self.path in ("/pattern", "/diagnostic", "/parade") and not is_enabled():
                self._json(503, {"error": "Pi is outside its scheduled active hours"})
                return
            if self.path == "/stop":
                status = request_stop()
                self._json(202, {"status": status})
                return
            if self.path == "/skip":
                current = request_skip()
                if current is None:
                    self._json(409, {"error": "no parade is playing"})
                    return
                self._json(202, {"status": "skipping", "current": current})
                return
            if self.path == "/report":
                with STATE_LOCK:
                    current = STATE["current"]
                timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
                try:
                    with REPORTS_LOCK:
                        with REPORTS_FILE.open("a", encoding="utf-8") as report_file:
                            report_file.write(f"{timestamp}\t{current}\n")
                except OSError as error:
                    self._json(500, {"error": f"could not save report: {error}"})
                    return
                self._json(201, {"reported": current, "timestamp": timestamp})
                return
            if self.path == "/diagnostic":
                enqueue_diagnostic()
                self._json(202, {"status": "queued", "current": "diagnostic"})
                return
            if self.path == "/parade":
                try:
                    parade = list_parade_examples()
                except ValueError as error:
                    self._json(400, {"error": str(error)})
                    return
                enqueue_parade(parade)
                self._json(202, {"status": "queued", "current": "parade", "examples": len(parade)})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > MAX_REQUEST_BYTES:
                    raise ValueError("request body size is invalid")
                request = json.loads(self.rfile.read(length))
                if not isinstance(request, dict):
                    raise ValueError("request body must be an object")
                example = request.get("example")
                if not isinstance(example, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", example):
                    raise ValueError("example must be a non-empty search string")
                brightness = request.get("brightness", PIXEL_BRIGHTNESS)
                if (
                    not isinstance(brightness, (int, float))
                    or isinstance(brightness, bool)
                    or not 0 <= brightness <= 1
                ):
                    raise ValueError("brightness must be a number from 0 to 1")
                available = sorted(EXAMPLES_DIR.glob("*.json"))
                exact = [path for path in available if path.stem.casefold() == example.casefold()]
                matches = exact or [
                    path for path in available if example.casefold() in path.stem.casefold()
                ]
                if not matches:
                    self._json(404, {"error": "example not found"})
                    return
                if len(matches) > 1:
                    self._json(409, {"error": "example name is ambiguous", "matches": [path.stem for path in matches]})
                    return
                example_path = matches[0]
                with example_path.open() as animation_file:
                    animation = json.load(animation_file)
                fps, frames = validate_animation(animation)
            except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
                self._json(400, {"error": str(error)})
                return
            enqueue_pattern(example_path.stem, fps, frames, float(brightness))
            self._json(202, {"status": "queued", "current": example_path.stem})

        def log_message(self, format, *args):
            # Do not log request headers, which may contain credentials.
            super().log_message(format, *args)

    return Handler


def main():
    token = os.environ.get("CHRIMBUS_PI_API_KEY", "")
    if len(token) < 32:
        raise SystemExit("CHRIMBUS_PI_API_KEY must be a random secret of at least 32 characters")
    try:
        operating_window = operating_window_from_env()
    except ValueError as error:
        raise SystemExit(str(error)) from error
    shutdown_event = threading.Event()

    def is_enabled():
        return not shutdown_event.is_set() and operating_window_active(operating_window)

    host = os.environ.get("CHRIMBUS_PI_HOST", "0.0.0.0")
    port = int(os.environ.get("CHRIMBUS_PI_PORT", "8765"))

    def receive_remote_animation(animation):
        try:
            fps, frames = validate_animation(animation)
        except ValueError as error:
            print(f"Skipping invalid Railway animation: {error}", flush=True)
            return
        enqueue_remote_pattern(fps, frames, is_enabled)

    def playback_is_idle():
        if not is_enabled():
            return False
        with STATE_LOCK:
            return STATE["status"] == "idle" or (
                STATE["mode"] == "fallback" and STATE["status"] in ("queued", "playing")
            )

    def queue_fallback():
        enqueue_fallback(is_enabled)

    def monitor_schedule():
        was_enabled = is_enabled()
        while not shutdown_event.is_set():
            enabled = is_enabled()
            if enabled != was_enabled:
                if enabled:
                    print("Pi active window started", flush=True)
                    resume_fallback(is_enabled)
                else:
                    print("Pi active window ended; stopping playback", flush=True)
                    request_stop()
                was_enabled = enabled
            shutdown_event.wait(10)

    worker = threading.Thread(target=playback_worker, name="led-playback", daemon=True)
    railway_client = threading.Thread(
        target=poll_forever,
        args=(token, playback_is_idle, receive_remote_animation, queue_fallback, shutdown_event),
        name="railway-pattern-poller",
        daemon=True,
    )
    schedule_monitor = threading.Thread(target=monitor_schedule, name="pi-schedule", daemon=True)
    server = ThreadingHTTPServer((host, port), make_handler(token, is_enabled))

    def handle_sigterm(signum, frame):
        raise KeyboardInterrupt

    print(f"Chrimbus Pi control listening on {host}:{port}")
    if operating_window is None:
        print("Pi active window: all day", flush=True)
    else:
        start, stop = operating_window
        print(
            f"Pi active window: {start // 60:02d}:{start % 60:02d}-"
            f"{stop // 60:02d}:{stop % 60:02d} local time",
            flush=True,
        )
    try:
        signal.signal(signal.SIGTERM, handle_sigterm)
        worker.start()
        if is_enabled():
            enqueue_fallback(is_enabled)
        railway_client.start()
        schedule_monitor.start()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        shutdown_event.set()
        server.server_close()
        request_stop()
        with COMMAND_LOCK:
            try:
                COMMANDS.get_nowait()
            except queue.Empty:
                pass
            COMMANDS.put_nowait(PLAYBACK_SHUTDOWN)
        if worker.is_alive():
            worker.join()
        if schedule_monitor.is_alive():
            schedule_monitor.join(timeout=1)


if __name__ == "__main__":
    main()
