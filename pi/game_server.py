"""Local-network Pictionary sessions and WebSocket transport."""

import asyncio
import ipaddress
import json
import secrets
import threading
from pathlib import Path

from websockets.legacy.server import serve

from playback import PIXEL_COUNT, enqueue_game, request_stop, set_game_frame


PROMPTS_FILE = Path(__file__).resolve().parent / "pictionary-prompts.txt"
GEOMETRY_FILE = Path(__file__).resolve().parents[1] / "geometry/geometry.json"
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

    def draw(self, points):
        with self.lock:
            if not self.active or not isinstance(points, list) or len(points) > 2000:
                return
            for point in points:
                if not isinstance(point, list) or len(point) != 2:
                    continue
                try:
                    x, y = float(point[0]), float(point[1])
                except (ValueError, TypeError):
                    continue
                if not (0 <= x <= 1 and 0 <= y <= 1):
                    continue
                for index in range(PIXEL_COUNT):
                    px, py = self.geometry[str(index)]
                    if (px - x) ** 2 + (py - y) ** 2 < 0.0018:
                        self.frame[index] = (255, 255, 255)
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
                    self.draw(message.get("points", []))
                    if message.get("clear"):
                        with self.lock:
                            self.frame = [(0, 0, 0)] * PIXEL_COUNT
                            set_game_frame(self.frame)
                    payload = json.dumps({"type": "draw", "clear": bool(message.get("clear")),
                                          "points": message.get("points", [])[:2000]})
                    for connection in list(self.connections.values()):
                        if connection is not websocket:
                            try:
                                await connection.send(payload)
                            except Exception:
                                pass
                elif player_id in self.players and kind == "guess":
                    text = str(message.get("text", "")).strip()[:100]
                    if text:
                        await self.broadcast_guess(self.players[player_id]["name"], text)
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

    async def broadcast_guess(self, name, text):
        payload = json.dumps({"type": "guess", "name": name, "text": text})
        for websocket in list(self.connections.values()):
            try:
                await websocket.send(payload)
            except Exception:
                pass

    async def broadcast_draw_clear(self):
        payload = json.dumps({"type": "draw", "clear": True, "points": []})
        for websocket in list(self.connections.values()):
            try:
                await websocket.send(payload)
            except Exception:
                pass


class GameServer:
    def __init__(self, manager, host, port):
        self.manager, self.host, self.port = manager, host, port
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run, name="pictionary-websocket", daemon=True)

    def _run(self):
        asyncio.set_event_loop(self.loop)
        async def process_request(path, _headers):
            if path not in ("/", "/game"):
                return None
            body = (Path(__file__).resolve().parent / "game.html").read_bytes()
            return 200, [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body)))], body

        self.loop.run_until_complete(serve(self.manager.handler, self.host, self.port, ping_interval=20, ping_timeout=60, max_size=65536, process_request=process_request))
        self.loop.run_forever()

    def start(self):
        self.thread.start()

    def stop(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(timeout=2)
