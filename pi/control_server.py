"""Authenticated HTTP control for a single, LED-owning playback worker."""

import asyncio
import base64
import binascii
import hmac
import io
import ipaddress
import json
import os
import re
import signal
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, urlunsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from play_animation import PIXEL_BRIGHTNESS, validate_animation
from playback import (
    EXAMPLES_DIR,
    enqueue_diagnostic,
    enqueue_fallback,
    enqueue_parade,
    enqueue_pattern,
    enqueue_remote_pattern,
    get_status,
    is_idle_or_fallback,
    list_parade_examples,
    playback_worker,
    request_skip,
    request_stop,
    resume_fallback,
    shutdown_playback,
)
from railway_client import poll_forever
from game_server import GameManager, GameServer
import segno
from telephone import TelephoneManager


MAX_REQUEST_BYTES = 16_384
REPORTS_FILE = Path(__file__).resolve().parent / "reports.txt"
ADMIN_FILE = Path(__file__).resolve().parent / "admin.html"
SURFACE_CSS_FILE = Path(__file__).resolve().parents[1] / "web/src/style.css"
SCHEDULE_FILE = Path(__file__).resolve().parent / "admin-schedule.json"
REPORTS_LOCK = threading.Lock()
GAME_LIFECYCLE_LOCK = threading.Lock()
API_ADMIN_URL = os.environ.get("CHRIMBUS_API_ADMIN_URL", "https://api.chrimbus.rosygraph.com/admin/users")
OPERATING_WINDOW_LOCK = threading.Lock()
OPERATING_WINDOW = None


def operating_window_from_env():
    start_value = os.environ.get("CHRIMBUS_PI_START_TIME", "").strip()
    stop_value = os.environ.get("CHRIMBUS_PI_STOP_TIME", "").strip()
    return parse_operating_window(start_value, stop_value)


def parse_operating_window(start_value, stop_value):
    if not isinstance(start_value, str) or not isinstance(stop_value, str):
        raise ValueError("start and end must be HH:MM strings or empty")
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


def operating_window_values(window):
    if window is None:
        return {"start": "", "end": ""}
    start, end = window
    return {
        "start": f"{start // 60:02d}:{start % 60:02d}",
        "end": f"{end // 60:02d}:{end % 60:02d}",
    }


def load_admin_schedule(default):
    try:
        with SCHEDULE_FILE.open(encoding="utf-8") as schedule_file:
            values = json.load(schedule_file)
        if not isinstance(values, dict):
            raise ValueError("schedule must be an object")
        return parse_operating_window(values.get("start", ""), values.get("end", ""))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Could not load admin schedule; using environment schedule: {error}", flush=True)
        return default


def save_admin_schedule(window):
    values = operating_window_values(window)
    temporary_file = SCHEDULE_FILE.with_suffix(".json.tmp")
    with temporary_file.open("w", encoding="utf-8") as schedule_file:
        json.dump(values, schedule_file)
        schedule_file.write("\n")
    temporary_file.replace(SCHEDULE_FILE)


def operating_window_active(window):
    if window is None:
        return True
    start, stop = window
    now = datetime.now()
    current = now.hour * 60 + now.minute
    if start < stop:
        return start <= current < stop
    return current >= start or current < stop


def api_admin_request(path="", method="GET", payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        API_ADMIN_URL + path,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {os.environ.get('CHRIMBUS_PI_API_KEY', '')}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except HTTPError as error:
        try:
            return error.code, json.loads(error.read())
        except (ValueError, json.JSONDecodeError):
            return error.code, {"error": "API service rejected the request"}
    except (URLError, TimeoutError, OSError, ValueError) as error:
        return 502, {"error": f"API service unavailable: {error}"}












def make_handler(api_token, is_enabled=lambda: True, game_manager=None, telephone_manager=None):
    class Handler(BaseHTTPRequestHandler):
        def _json(self, status, payload):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self, challenge=False):
            supplied = self.headers.get("Authorization", "")
            expected = f"Bearer {api_token}"
            authorized = hmac.compare_digest(supplied, expected)
            if supplied.startswith("Basic "):
                try:
                    decoded = base64.b64decode(supplied[6:], validate=True).decode("utf-8")
                    username, separator, password = decoded.partition(":")
                    authorized = (
                        bool(separator)
                        and username == "chrimbus"
                        and hmac.compare_digest(password, api_token)
                    )
                except (binascii.Error, UnicodeDecodeError, ValueError):
                    authorized = False
            if authorized:
                return True
            if challenge:
                body = b"Authentication required"
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="Chrimbus admin"')
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self._json(401, {"error": "unauthorized"})
            return False

        def _local_only(self):
            try:
                address = ipaddress.ip_address(self.client_address[0])
            except ValueError:
                address = None
            if address is not None and (
                address.is_private or address.is_loopback or address.is_link_local
            ):
                return True
            self._json(403, {"error": "admin is only available on the local network"})
            return False

        def _body_json(self):
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_REQUEST_BYTES:
                raise ValueError("request body size is invalid")
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict):
                raise ValueError("request body must be an object")
            return request

        def do_GET(self):
            if self.path in ("/admin", "/admin/users", "/admin.css"):
                if not self._local_only() or not self._authorized(challenge=True):
                    return
                try:
                    asset = ADMIN_FILE if self.path in ("/admin", "/admin/users") else SURFACE_CSS_FILE
                    body = asset.read_bytes()
                except OSError as error:
                    self._json(500, {"error": f"could not read admin asset: {error}"})
                    return
                self.send_response(200)
                content_type = "text/html; charset=utf-8" if self.path in ("/admin", "/admin/users") else "text/css; charset=utf-8"
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            parsed_path = urlsplit(self.path)
            if parsed_path.path == "/pictionary/qr.svg":
                if not self._local_only() or not self._authorized():
                    return
                game_type = parse_qs(parsed_path.query).get("game", ["pictionary"])[0]
                manager = telephone_manager if game_type == "telephone" else game_manager
                if game_type not in ("pictionary", "telephone"):
                    self._json(400, {"error": "unknown game"})
                    return
                game = manager.status()
                pin = parse_qs(parsed_path.query).get("pin", [""])[0]
                if not game["active"] or pin != game["pin"]:
                    self._json(404, {"error": "no active game"})
                    return
                hostname = urlsplit(f"//{self.headers.get('Host', '')}").hostname
                if not hostname:
                    self._json(400, {"error": "could not determine Pi hostname"})
                    return
                path = "/telephone" if game_type == "telephone" else "/"
                target = urlunsplit(("http", f"{hostname}:{game['port']}", path, f"pin={pin}", ""))
                image = segno.make(target, error="m")
                output = io.BytesIO()
                image.save(output, kind="svg", scale=5, border=2, dark="#12151b", light="#ffffff")
                body = output.getvalue()
                self.send_response(200)
                self.send_header("Content-Type", "image/svg+xml")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path not in ("/status", "/examples", "/schedule", "/admin/users/list", "/pictionary", "/telephone"):
                self._json(404, {"error": "not found"})
                return
            if self.path in ("/examples", "/schedule", "/admin/users/list") and not self._local_only():
                return
            if not self._authorized():
                return
            if self.path == "/admin/users/list":
                status, result = api_admin_request()
                self._json(status, result)
                return
            if self.path == "/pictionary":
                self._json(200, game_manager.status())
                return
            if self.path == "/telephone":
                self._json(200, telephone_manager.status())
                return
            if self.path == "/examples":
                self._json(200, {"examples": [path.stem for path in sorted(EXAMPLES_DIR.glob("*.json"))]})
                return
            if self.path == "/schedule":
                with OPERATING_WINDOW_LOCK:
                    self._json(200, operating_window_values(OPERATING_WINDOW))
                return
            self._json(200, get_status())

        def do_POST(self):
            if self.path not in ("/pattern", "/stop", "/diagnostic", "/parade", "/skip", "/report", "/schedule", "/admin/users/create", "/pictionary/start", "/pictionary/end", "/telephone/start", "/telephone/begin", "/telephone/end", "/telephone/reveal/next") and not re.fullmatch(r"/admin/users/[0-9]+/revoke", self.path):
                self._json(404, {"error": "not found"})
                return
            if (self.path == "/schedule" or self.path.startswith("/admin/users/")) and not self._local_only():
                return
            if not self._authorized():
                return
            if self.path == "/pictionary/start":
                try:
                    with GAME_LIFECYCLE_LOCK:
                        telephone_manager.end()
                        result = game_manager.start()
                    self._json(202, result)
                except (OSError, ValueError) as error:
                    self._json(400, {"error": str(error)})
                return
            if self.path == "/pictionary/end":
                with GAME_LIFECYCLE_LOCK:
                    result = game_manager.end()
                self._json(200, result)
                return
            if self.path == "/telephone/start":
                try:
                    with GAME_LIFECYCLE_LOCK:
                        game_manager.end()
                        result = telephone_manager.start()
                    self._json(202, result)
                except (OSError, ValueError) as error:
                    self._json(400, {"error": str(error)})
                return
            if self.path == "/telephone/begin":
                try:
                    self._json(202, telephone_manager.begin())
                except ValueError as error:
                    self._json(409, {"error": str(error)})
                return
            if self.path == "/telephone/end":
                with GAME_LIFECYCLE_LOCK:
                    result = telephone_manager.end()
                self._json(200, result)
                return
            if self.path == "/telephone/reveal/next":
                try:
                    if telephone_manager.loop is None:
                        raise ValueError("game server is not ready")
                    future = asyncio.run_coroutine_threadsafe(telephone_manager.reveal_next(), telephone_manager.loop)
                    self._json(200, future.result(timeout=5))
                except (ValueError, TimeoutError) as error:
                    self._json(409, {"error": str(error)})
                return
            if self.path == "/admin/users/create":
                try:
                    request = self._body_json()
                    username = request.get("username")
                    if not isinstance(username, str) or not re.fullmatch(r"[A-Za-z0-9_.@-]{1,64}", username.strip()):
                        raise ValueError("username must be 1–64 letters, numbers, dots, underscores, @ or hyphens")
                    status, result = api_admin_request("", "POST", {"username": username.strip()})
                    self._json(status, result)
                except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
                    self._json(400, {"error": str(error)})
                return
            revoke = re.fullmatch(r"/admin/users/([0-9]+)/revoke", self.path)
            if revoke:
                status, result = api_admin_request(f"/{revoke.group(1)}", "DELETE")
                self._json(status, result)
                return
            if self.path in ("/pattern", "/diagnostic", "/parade") and not is_enabled():
                self._json(503, {"error": "Pi is outside its scheduled active hours"})
                return
            if self.path == "/schedule":
                global OPERATING_WINDOW
                try:
                    request = self._body_json()
                    start = request.get("start", "")
                    end = request.get("end", "")
                    if not isinstance(start, str) or not isinstance(end, str):
                        raise ValueError("start and end must be HH:MM strings or empty")
                    window = parse_operating_window(start, end)
                    save_admin_schedule(window)
                except OSError as error:
                    self._json(500, {"error": f"could not save schedule: {error}"})
                    return
                except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
                    self._json(400, {"error": str(error)})
                    return
                was_enabled = is_enabled()
                with OPERATING_WINDOW_LOCK:
                    OPERATING_WINDOW = window
                if was_enabled and not is_enabled():
                    request_stop()
                elif not was_enabled and is_enabled():
                    resume_fallback(is_enabled)
                self._json(200, operating_window_values(window))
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
                current = get_status()["current"]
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
    global OPERATING_WINDOW
    token = os.environ.get("CHRIMBUS_PI_API_KEY", "")
    if len(token) < 32:
        raise SystemExit("CHRIMBUS_PI_API_KEY must be a random secret of at least 32 characters")
    try:
        operating_window = load_admin_schedule(operating_window_from_env())
    except ValueError as error:
        raise SystemExit(str(error)) from error
    with OPERATING_WINDOW_LOCK:
        OPERATING_WINDOW = operating_window
    shutdown_event = threading.Event()

    def is_enabled():
        with OPERATING_WINDOW_LOCK:
            window = OPERATING_WINDOW
        return not shutdown_event.is_set() and operating_window_active(window)

    host = os.environ.get("CHRIMBUS_PI_HOST", "0.0.0.0")
    port = int(os.environ.get("CHRIMBUS_PI_PORT", "8765"))
    game_host = os.environ.get("CHRIMBUS_GAME_HOST", "0.0.0.0")
    game_port = int(os.environ.get("CHRIMBUS_GAME_PORT", "8766"))
    game_websocket_port = int(os.environ.get("CHRIMBUS_GAME_WS_PORT", "8767"))

    def receive_remote_animation(animation):
        try:
            fps, frames = validate_animation(animation)
        except ValueError as error:
            print(f"Skipping invalid Railway animation: {error}", flush=True)
            return
        enqueue_remote_pattern(fps, frames, is_enabled)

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
        args=(token, lambda: is_idle_or_fallback(is_enabled), receive_remote_animation, queue_fallback, shutdown_event),
        name="railway-pattern-poller",
        daemon=True,
    )
    schedule_monitor = threading.Thread(target=monitor_schedule, name="pi-schedule", daemon=True)
    game_manager = GameManager(game_port)
    telephone_manager = TelephoneManager(game_port)
    game_server = GameServer({"pictionary": game_manager, "telephone": telephone_manager}, game_host, game_port, game_websocket_port)
    server = ThreadingHTTPServer((host, port), make_handler(token, is_enabled, game_manager, telephone_manager))

    def handle_sigterm(signum, frame):
        raise KeyboardInterrupt

    print(f"Chrimbus Pi control listening on {host}:{port}")
    print(f"Chrimbus game pages listening on http://{game_host}:{game_port}", flush=True)
    print(f"Chrimbus game WebSocket listening on {game_host}:{game_websocket_port}", flush=True)
    if OPERATING_WINDOW is None:
        print("Pi active window: all day", flush=True)
    else:
        start, stop = OPERATING_WINDOW
        print(
            f"Pi active window: {start // 60:02d}:{start % 60:02d}-"
            f"{stop // 60:02d}:{stop % 60:02d} local time",
            flush=True,
        )
    try:
        signal.signal(signal.SIGTERM, handle_sigterm)
        worker.start()
        game_server.start()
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
        game_server.stop()
        shutdown_playback(worker)
        if schedule_monitor.is_alive():
            schedule_monitor.join(timeout=1)


if __name__ == "__main__":
    main()
