"""Local-network Pictionary sessions and WebSocket transport."""

import asyncio
import ipaddress
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from websockets.legacy.server import serve

from playback import PIXEL_COUNT, enqueue_game, request_stop, set_game_frame


PROMPTS_FILE = Path(__file__).resolve().parent / "pictionary-prompts.txt"
GEOMETRY_FILE = Path(__file__).resolve().parents[1] / "geometry/geometry.json"
SURFACE_CSS_FILE = Path(__file__).resolve().parents[1] / "web/src/style.css"
GRACE_SECONDS = 300


class GameManager:
    def __init__(self, port=8766):
        self.port = port
        self.lock = threading.RLock()
        self.active = False
        self.pin = None
        self.players = {}
        self.prompt = None
        self.drawer = None
        self.connections = {}
        self.frame = [(0, 0, 0)] * PIXEL_COUNT
        self.geometry = json.loads(GEOMETRY_FILE.read_text(encoding="utf-8"))["pixels"]

    def start(self):
        prompts = [line.strip() for line in PROMPTS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not prompts:
            raise ValueError("prompt file has no prompts")
        with self.lock:
            self.active = True
            self.pin = f"{secrets.randbelow(1_000_000):06d}"
            self.players = {}
            self.connections = {}
            self.prompt = secrets.choice(prompts)
            self.drawer = None
            self.frame = [(0, 0, 0)] * PIXEL_COUNT
            set_game_frame(self.frame)
            enqueue_game()
            return {"active": True, "pin": self.pin}

    def end(self):
        with self.lock:
            self.active = False
            self.pin = None
            self.players = {}
            self.connections = {}
            self.prompt = None
            self.drawer = None
            self.frame = [(0, 0, 0)] * PIXEL_COUNT
            set_game_frame(self.frame)
            request_stop()
            return {"active": False}

    def status(self):
        with self.lock:
            return {"active": self.active, "pin": self.pin, "port": self.port,
                    "players": [{"id": p["id"], "name": p["name"], "score": p["score"], "connected": p["connected"]}
                                for p in self.players.values()],
                    "drawer": self.drawer}

    async def send_state(self, websocket):
        with self.lock:
            data = {"type": "state", "active": self.active, "pin": self.pin,
                    "players": [{"id": p["id"], "name": p["name"], "score": p["score"], "connected": p["connected"]}
                                for p in self.players.values()],
                    "pixels": [[i, list(color)] for i, color in enumerate(self.frame) if color != (0, 0, 0)],
                    "drawer": self.drawer}
            player_id = getattr(websocket, "player_id", None)
            if player_id == self.drawer:
                data["prompt"] = self.prompt
        await websocket.send(json.dumps(data))

    async def broadcast(self):
        for websocket in list(self.connections.values()):
            try:
                await self.send_state(websocket)
            except Exception:
                pass

    def draw(self, indices):
        with self.lock:
            if not self.active or not isinstance(indices, list) or len(indices) > PIXEL_COUNT:
                return
            allowed_colors = {(0, 0, 0), (255, 255, 255), (255, 40, 40), (40, 220, 90), (50, 120, 255), (255, 210, 45)}
            for entry in indices:
                if not isinstance(entry, list) or len(entry) != 2:
                    continue
                index, color = entry
                if (isinstance(index, int) and not isinstance(index, bool) and 0 <= index < PIXEL_COUNT
                        and isinstance(color, list) and len(color) == 3
                        and all(isinstance(channel, int) and not isinstance(channel, bool) for channel in color)):
                    rgb = tuple(color)
                    if rgb in allowed_colors:
                        self.frame[index] = rgb
            set_game_frame(self.frame)

    async def handler(self, websocket):
        remote = websocket.remote_address
        try:
            address = ipaddress.ip_address(remote[0]) if remote else None
        except ValueError:
            address = None
        if address is None or not (address.is_private or address.is_loopback or address.is_link_local):
            await websocket.close(code=1008, reason="Pictionary is available on the local network")
            return
        player_id = None
        try:
            async for raw in websocket:
                try:
                    message = json.loads(raw)
                except (ValueError, TypeError):
                    continue
                if not isinstance(message, dict):
                    continue
                kind = message.get("type")
                if kind == "join":
                    token = message.get("token")
                    name = str(message.get("name", "")).strip()[:32]
                    pin = str(message.get("pin", ""))
                    with self.lock:
                        if not self.active or pin != self.pin:
                            await websocket.send(json.dumps({"type": "error", "error": "PIN is invalid or game is not active"}))
                            continue
                        existing = self.players.get(token) if isinstance(token, str) else None
                        if existing:
                            player_id = token
                        elif name:
                            player_id = secrets.token_urlsafe(24)
                            self.players[player_id] = {"id": player_id, "name": name, "score": 0, "connected": True}
                            if self.drawer is None:
                                self.drawer = player_id
                        else:
                            await websocket.send(json.dumps({"type": "error", "error": "enter a name"}))
                            continue
                        self.players[player_id]["connected"] = True
                        websocket.player_id = player_id
                        self.connections[player_id] = websocket
                    await websocket.send(json.dumps({"type": "joined", "token": player_id}))
                    await self.broadcast()
                elif player_id in self.players and kind == "draw" and player_id == self.drawer:
                    pixels = message.get("pixels", [])
                    if not isinstance(pixels, list) or len(pixels) > PIXEL_COUNT:
                        continue
                    if message.get("clear"):
                        with self.lock:
                            self.frame = [(0, 0, 0)] * PIXEL_COUNT
                            set_game_frame(self.frame)
                    else:
                        self.draw(pixels)
                    payload = json.dumps({"type": "draw", "clear": bool(message.get("clear")), "pixels": pixels})
                    for connection in list(self.connections.values()):
                        if connection is not websocket:
                            try:
                                await connection.send(payload)
                            except Exception:
                                pass
                elif player_id in self.players and kind == "award" and player_id == self.drawer:
                    winner = message.get("player")
                    with self.lock:
                        if winner in self.players and winner != self.drawer:
                            self.players[winner]["score"] += 1
                            self.drawer = winner
                            prompts = [line.strip() for line in PROMPTS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
                            self.prompt = secrets.choice(prompts)
                            self.frame = [(0, 0, 0)] * PIXEL_COUNT
                            set_game_frame(self.frame)
                            await self.broadcast_draw_clear()
                    await self.broadcast()
                elif player_id in self.players and kind == "no_guess" and player_id == self.drawer:
                    with self.lock:
                        player_ids = list(self.players)
                        if player_ids:
                            self.drawer = player_ids[(player_ids.index(player_id) + 1) % len(player_ids)]
                            prompts = [line.strip() for line in PROMPTS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
                            self.prompt = secrets.choice(prompts)
                            self.frame = [(0, 0, 0)] * PIXEL_COUNT
                            set_game_frame(self.frame)
                            await self.broadcast_draw_clear()
                    await self.broadcast()
        finally:
            if player_id:
                disconnected = False
                with self.lock:
                    if self.connections.get(player_id) is websocket:
                        self.players[player_id]["connected"] = False
                        self.connections.pop(player_id, None)
                        disconnected = True
                if disconnected:
                    await self.broadcast()
                await asyncio.sleep(GRACE_SECONDS)
                with self.lock:
                    player = self.players.get(player_id)
                    if player and not player["connected"]:
                        self.players.pop(player_id, None)
                        if self.drawer == player_id:
                            self.drawer = next(iter(self.players), None)

    async def broadcast_draw_clear(self):
        payload = json.dumps({"type": "draw", "clear": True, "pixels": []})
        for websocket in list(self.connections.values()):
            try:
                await websocket.send(payload)
            except Exception:
                pass


class GameServer:
    def __init__(self, managers, host, port, websocket_port):
        self.managers, self.host, self.port, self.websocket_port = managers, host, port, websocket_port
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run, name="pictionary-websocket", daemon=True)
        self.http_thread = None

    def _make_http_server(self):
        geometry = self.managers["pictionary"].geometry
        websocket_port = self.websocket_port
        managers = self.managers

        class GamePageHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                try:
                    address = ipaddress.ip_address(self.client_address[0])
                except ValueError:
                    address = None
                if address is None or not (address.is_private or address.is_loopback or address.is_link_local):
                    self.send_error(403, "Pictionary is available on the local network")
                    return
                route = urlsplit(self.path).path
                if route == "/surface.css":
                    try:
                        body = SURFACE_CSS_FILE.read_bytes()
                    except OSError:
                        self.send_error(500, "surface styles unavailable")
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "text/css; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                game = "telephone" if route == "/telephone" else "pictionary"
                if route not in ("/", "/game", "/pictionary", "/telephone"):
                    self.send_error(404, "not found")
                    return
                page = "telephone.html" if game == "telephone" else "game.html"
                html = (Path(__file__).resolve().parent / page).read_text(encoding="utf-8")
                ordered_geometry = [geometry[str(index)] for index in range(PIXEL_COUNT)]
                html = html.replace("__PIXEL_GEOMETRY__", json.dumps(ordered_geometry, separators=(",", ":")))
                html = html.replace("__WS_PORT__", str(websocket_port))
                html = html.replace("__WS_PATH__", f"/ws/{game}")
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                return

        return ThreadingHTTPServer((self.host, self.port), GamePageHandler)

    def _run(self):
        asyncio.set_event_loop(self.loop)
        async def dispatch(websocket):
            route = urlsplit(websocket.path).path
            game = "telephone" if route == "/ws/telephone" else "pictionary"
            await self.managers[game].handler(websocket)

        self.loop.run_until_complete(serve(dispatch, self.host, self.websocket_port, ping_interval=20, ping_timeout=60, max_size=65536))
        self.loop.run_forever()

    def start(self):
        self.http_server = self._make_http_server()
        self.http_thread = threading.Thread(target=self.http_server.serve_forever, name="pictionary-http", daemon=True)
        self.http_thread.start()
        self.thread.start()

    def stop(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(timeout=2)
        if hasattr(self, "http_server"):
            self.http_server.shutdown()
            self.http_server.server_close()
        if self.http_thread and self.http_thread.is_alive():
            self.http_thread.join(timeout=2)
