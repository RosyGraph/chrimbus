"""Telephone-game rounds, private chains, and reveal state."""

import asyncio
import colorsys
import ipaddress
import json
import math
import secrets
import threading
import time
from pathlib import Path

from playback import EXAMPLES_DIR, PIXEL_COUNT, enqueue_game, request_stop, set_game_frame
from play_animation import validate_animation


GEOMETRY_FILE = Path(__file__).resolve().parents[1] / "geometry/geometry.json"
ROUND_TYPES = ("write", "draw", "write", "draw", "write")
ROUND_SECONDS = {"write": 30, "draw": 60}
LED_TRANSITIONS = ("encounter_spiral", "circle", "rg_bars", "checkerboard", "blinds", "diamond", "spiral")
REVEAL_PROMPT_SECONDS = 3
REVEAL_DRAWING_SECONDS = 8
SUMMARY_SLIDE_HOLD_SECONDS = 2.5
SUMMARY_FADE_STEPS = 12
ALLOWED_COLORS = {(255, 255, 255), (255, 40, 40), (40, 220, 90), (50, 120, 255), (255, 210, 45)}
DIGITS = {
    "0": ("111", "101", "101", "101", "111"), "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"), "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"), "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"), "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"), "9": ("111", "101", "111", "001", "111"),
}
GLYPHS = {**DIGITS, "G": ("110", "100", "101", "101", "111"),
          "O": ("111", "101", "101", "101", "111")}
GO_GLYPHS = {
    "G": ("0111110", "1100011", "1100011", "1100000", "1100000", "1100111",
          "1100011", "1100011", "1100011", "1100011", "0111110"),
    "O": ("0111110", "1100011", "1100011", "1100011", "1100011", "1100011",
          "1100011", "1100011", "1100011", "1100011", "0111110"),
}


class TelephoneManager:
    def __init__(self, port=8766):
        self.port = port
        self.lock = threading.RLock()
        self.active = False
        self.pin = None
        self.players = {}
        self.connections = {}
        self.chains = {}
        self.assignments = {}
        self.round_index = 0
        self.submissions = {}
        self.phase = "lobby"
        self.deadline = None
        self.round_started = None
        self.reveal_index = -1
        self.frame = [(0, 0, 0)] * PIXEL_COUNT
        self.timer_generation = 0
        self.timer_task = None
        self.effect_task = None
        self.countdown_generation = 0
        self.countdown_value = None
        self.countdown_started = None
        self.loop = None
        self.geometry = json.loads(GEOMETRY_FILE.read_text(encoding="utf-8"))["pixels"]
        self.reveal_generation = 0
        self.reveal_drawing_step = 0
        self.reveal_events = []
        self.reveal_stage = None
        self.reveal_complete = False
        self.transition_animations = {}

    def start(self):
        with self.lock:
            self.active = True
            self.pin = f"{secrets.randbelow(1_000_000):06d}"
            self.players = {}
            self.connections = {}
            self.chains = {}
            self.assignments = {}
            self.round_index = 0
            self.submissions = {}
            self.phase = "lobby"
            self.deadline = None
            self.countdown_value = None
            self.countdown_generation += 1
            self.reveal_index = -1
            self.reveal_generation += 1
            self.reveal_drawing_step = 0
            self.reveal_events = []
            self.reveal_stage = None
            self.reveal_complete = False
            self.frame = [(0, 0, 0)] * PIXEL_COUNT
            self.timer_generation += 1
            set_game_frame(self.frame)
            enqueue_game()
            return {"active": True, "pin": self.pin}

    def begin(self):
        with self.lock:
            if not self.active or self.phase != "lobby":
                raise ValueError("game is not waiting in the lobby")
            if sum(player["connected"] for player in self.players.values()) < 2:
                raise ValueError("at least two players must join before starting rounds")
            self.phase = "countdown"
            self.round_index = 0
            self.submissions = {}
            if self.loop is None:
                raise ValueError("game server is not ready")
            self.countdown_value = "3"
            self.countdown_generation += 1
            generation = self.countdown_generation
            self._display_frame()
            self.loop.call_soon_threadsafe(lambda: self.loop.create_task(self._countdown(generation)))
            self.loop.call_soon_threadsafe(lambda: self.loop.create_task(self.broadcast()))
            return {"active": True, "phase": self.phase, "round": 1}

    def end(self):
        with self.lock:
            self.active = False
            self.pin = None
            self.players = {}
            self.connections = {}
            self.chains = {}
            self.assignments = {}
            self.submissions = {}
            self.phase = "lobby"
            self.deadline = None
            self.countdown_value = None
            self.countdown_generation += 1
            self.reveal_index = -1
            self.reveal_generation += 1
            self.reveal_drawing_step = 0
            self.reveal_events = []
            self.reveal_stage = None
            self.reveal_complete = False
            self.frame = [(0, 0, 0)] * PIXEL_COUNT
            self.timer_generation += 1
            set_game_frame(self.frame)
            request_stop()
            return {"active": False}

    def status(self):
        with self.lock:
            return {"active": self.active, "pin": self.pin, "port": self.port,
                    "phase": self.phase, "round": self.round_index + 1 if self.phase != "reveal" else len(ROUND_TYPES),
                    "total_rounds": len(ROUND_TYPES),
                    "players": [{"id": p["id"], "name": p["name"], "connected": p["connected"]}
                                for p in self.players.values()],
                    "chains": len(self.chains), "revealed": self.reveal_index + 1}

    def _display_frame(self):
        frame = [(0, 0, 0)] * PIXEL_COUNT
        connected = [player for player in self.players.values() if player["connected"]]
        if self.phase == "lobby":
            self._draw_number(frame, len(connected), (40, 220, 90))
        elif self.phase == "countdown":
            value = self.countdown_value or "3"
            if value.isdigit():
                self._draw_round_number(frame, int(value))
            elif value == "GO":
                self._draw_go(frame)
            else:
                self._draw_text(frame, value, (255, 255, 255))
        elif self.phase in ("write", "draw"):
            seconds = max(0, int(self.deadline - time.monotonic() + 0.999)) if self.deadline else 0
            self._draw_round_number(frame, seconds)
            digit_leds = set(self._number_leds(seconds))
            available_leds = [index for index in range(PIXEL_COUNT) if index not in digit_leds]
            all_players = list(self.players.values())
            for i, player in enumerate(all_players):
                target_x = (i + 1) / (len(all_players) + 1)
                target_y = 0.9
                led = min(available_leds, key=lambda n: (self.geometry[str(n)][0] - target_x) ** 2 + (self.geometry[str(n)][1] - target_y) ** 2)
                frame[led] = ((40, 220, 90) if player["id"] in self.submissions else
                              (255, 210, 45) if player["connected"] else (255, 40, 40))
        elif self.phase == "reveal" and self.reveal_index >= 0:
            owner = list(self.chains)[self.reveal_index]
            drawings = [entry for entry in self.chains[owner] if entry["type"] == "draw" and not entry.get("skipped")]
            if drawings and 0 <= self.reveal_drawing_step < len(drawings):
                entry = drawings[min(self.reveal_drawing_step, len(drawings) - 1)]
                for pixel in entry["pixels"]:
                    if isinstance(pixel, list) and len(pixel) == 2:
                        index, color = pixel
                        if isinstance(index, int) and 0 <= index < PIXEL_COUNT and tuple(color) in ALLOWED_COLORS:
                            frame[index] = tuple(color)
        self.frame = frame
        set_game_frame(frame)

    def _number_leds(self, number):
        text = str(max(0, number))
        if len(text) > 2:
            text = text[-3:]
            active = set()
            start_x = (17 - (3 * len(text) + 2 * (len(text) - 1))) // 2
            for digit_index, digit in enumerate(text):
                for row, line in enumerate(GLYPHS[digit]):
                    for column, value in enumerate(line):
                        if value == "1":
                            active.add((start_x + digit_index * 5 + column, 3 + row))
        else:
            segments = {
                "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd",
                "4": "fgbc", "5": "afgcd", "6": "afgecd", "7": "abc",
                "8": "abcdefg", "9": "abfgcd",
            }
            start_x = (17 - (7 * len(text) + max(0, len(text) - 1))) // 2
            active = set()
            for digit_index, digit in enumerate(text):
                x0 = start_x + digit_index * 8
                seg = set(segments[digit])
                if "a" in seg: active.update((x, 0) for x in range(x0 + 1, x0 + 6))
                if "b" in seg: active.update((x0 + 6, y) for y in range(1, 5))
                if "c" in seg: active.update((x0 + 6, y) for y in range(6, 10))
                if "d" in seg: active.update((x, 10) for x in range(x0 + 1, x0 + 6))
                if "e" in seg: active.update((x0, y) for y in range(6, 10))
                if "f" in seg: active.update((x0, y) for y in range(1, 5))
                if "g" in seg: active.update((x, 5) for x in range(x0 + 1, x0 + 6))
        return [index for index in range(PIXEL_COUNT)
                if (round(self.geometry[str(index)][0] * 16),
                    round(self.geometry[str(index)][1] * 11)) in active]

    def _draw_round_number(self, frame, number):
        leds = self._number_leds(number)
        if not leds:
            return
        animation_started = self.countdown_started if self.phase == "countdown" else self.round_started
        elapsed = time.monotonic() - (animation_started or time.monotonic())
        for position, led in enumerate(leds):
            rgb = colorsys.hsv_to_rgb((position / len(leds) + elapsed * 0.3) % 1, 0.95, 1)
            rgb = tuple(channel * 255 for channel in rgb)
            frame[led] = tuple(round(channel) for channel in rgb)

    def _draw_number(self, frame, number, color):
        for index in self._number_leds(number):
            frame[index] = color

    def _draw_text(self, frame, text, color):
        character_width = 3
        character_gap = 2
        text_width = character_width * len(text) + character_gap * (len(text) - 1)
        start_x = (17 - text_width) // 2
        start_y = 3
        active = set()
        for digit_index, digit in enumerate(text):
            for row, line in enumerate(GLYPHS[digit]):
                for column, value in enumerate(line):
                    if value == "1":
                        active.add((start_x + digit_index * (character_width + character_gap) + column, start_y + row))
        for index in range(PIXEL_COUNT):
            x, y = self.geometry[str(index)]
            cell = (round(x * 16), round(y * 11))
            if cell in active:
                frame[index] = color

    def _draw_go(self, frame):
        active = set()
        for glyph_index, letter in enumerate("GO"):
            for row, line in enumerate(GO_GLYPHS[letter]):
                for column, value in enumerate(line):
                    if value == "1":
                        active.add((glyph_index * 10 + column, row))
        for index in range(PIXEL_COUNT):
            x, y = self.geometry[str(index)]
            if (round(x * 16), round(y * 11)) in active:
                frame[index] = (255, 210, 45)

    def _player_state(self, player_id):
        player = self.players[player_id]
        submitted = [{"id": p["id"], "name": p["name"], "connected": p["connected"],
                      "submitted": p["id"] in self.submissions} for p in self.players.values()]
        state = {"type": "state", "active": self.active, "phase": self.phase,
                 "round": min(self.round_index + 1, len(ROUND_TYPES)), "total_rounds": len(ROUND_TYPES),
                 "round_type": ROUND_TYPES[min(self.round_index, len(ROUND_TYPES) - 1)],
                 "seconds_left": max(0, int(self.deadline - time.monotonic() + 0.999)) if self.deadline else 0,
                 "countdown": self.countdown_value,
                 "players": submitted, "own_submitted": player_id in self.submissions,
                 "can_start": (self.phase == "lobby" and bool(self.players)
                               and player_id == next(iter(self.players))
                               and sum(p["connected"] for p in self.players.values()) >= 2),
                 "start_player": (self.players[next(iter(self.players))]["name"] if self.players else None)}
        if self.phase in ("write", "draw"):
            owner = self.assignments.get(player_id)
            chain = self.chains.get(owner, [])
            state["input"] = chain[-1] if chain else None
        elif self.phase == "reveal" and self.reveal_complete:
            owners = list(self.chains)
            all_chains = []
            for index, owner in enumerate(owners):
                chain = list(self.chains[owner])
                all_chains.append({"owner": owner,
                                   "name": self.players.get(owner, {}).get("name", chain[0].get("author", "Player")),
                                   "chain": chain, "index": index + 1, "total": len(owners)})
            if all_chains:
                state["reveal"] = {"mode": "summary", "index": len(all_chains),
                                   "total": len(owners), "chains": all_chains}
        elif self.phase == "reveal" and self.reveal_index >= 0:
            state["reveal"] = {"mode": "live", "stage": self.reveal_stage,
                               "events": list(self.reveal_events)}
        return state

    async def _send_state(self, websocket):
        player_id = getattr(websocket, "player_id", None)
        if player_id and player_id in self.players:
            await websocket.send(json.dumps(self._player_state(player_id)))

    async def broadcast(self):
        for websocket in list(self.connections.values()):
            try:
                await self._send_state(websocket)
            except Exception:
                pass

    def _start_timer(self):
        if self.loop is None or self.phase not in ("write", "draw"):
            return
        seconds = ROUND_SECONDS[self.phase]
        self.round_started = time.monotonic()
        self.deadline = self.round_started + seconds
        self.timer_generation += 1
        generation = self.timer_generation
        self._display_frame()
        if self.timer_task and not self.timer_task.done() and self.timer_task is not asyncio.current_task():
            self.timer_task.cancel()
        self.timer_task = self.loop.create_task(self._timer(generation))
        self.effect_task = self.loop.create_task(self._animate_display(generation))

    async def _animate_display(self, generation):
        while True:
            await asyncio.sleep(1 / 16)
            with self.lock:
                if (not self.active or generation != self.timer_generation
                        or self.phase not in ("write", "draw")):
                    return
                self._display_frame()

    async def _timer(self, generation):
        while True:
            await asyncio.sleep(1)
            with self.lock:
                if not self.active or generation != self.timer_generation or self.phase not in ("write", "draw"):
                    return
                expired = time.monotonic() >= self.deadline
                self._display_frame()
            await self.broadcast()
            if expired:
                await self._finish_round()
                return

    async def _countdown(self, generation):
        for value in ("3", "2", "1", "GO"):
            with self.lock:
                if not self.active or self.phase != "countdown" or generation != self.countdown_generation:
                    return
                self.countdown_value = value
                if value.isdigit():
                    self.countdown_started = time.monotonic()
                self._display_frame()
                if value.isdigit():
                    self.loop.create_task(self._animate_countdown(generation, value))
            await self.broadcast()
            await asyncio.sleep(1)
        transition = LED_TRANSITIONS[self.round_index % len(LED_TRANSITIONS)]
        await self._led_transition(generation, "countdown", transition)
        with self.lock:
            if not self.active or self.phase != "countdown" or generation != self.countdown_generation:
                return
            self.countdown_value = None
            self.phase = ROUND_TYPES[self.round_index]
            self._start_timer()
        await self.broadcast()

    async def _animate_countdown(self, generation, value):
        while True:
            await asyncio.sleep(1 / 16)
            with self.lock:
                if (not self.active or self.phase != "countdown"
                        or generation != self.countdown_generation
                        or self.countdown_value != value):
                    return
                self._display_frame()

    async def _led_transition(self, generation, source, style):
        if style == "rg_bars":
            try:
                if style not in self.transition_animations:
                    animation_path = EXAMPLES_DIR / "rg_bars.json"
                    animation = json.loads(animation_path.read_text(encoding="utf-8"))
                    self.transition_animations[style] = validate_animation(animation)
                fps, frames = self.transition_animations[style]
            except (OSError, ValueError) as error:
                print(f"Could not load LED transition rg_bars.json: {error}", flush=True)
                return
            for animation_frame in frames:
                with self.lock:
                    if not self._transition_is_current(generation, source):
                        return
                    self.frame = [tuple(pixel) for pixel in animation_frame]
                    set_game_frame(self.frame)
                await asyncio.sleep(1 / fps)
            return
        colors = ((255, 255, 255), (45, 220, 255), (255, 210, 45), (255, 45, 155))
        frame_count = 32 if style == "encounter_spiral" else 16
        for step in range(frame_count):
            with self.lock:
                if not self._transition_is_current(generation, source):
                    return
                if style == "encounter_spiral":
                    spiral_step = step if step < 16 else 31 - step
                    progress = spiral_step / 15
                else:
                    progress = step / 15
                frame = [(0, 0, 0)] * PIXEL_COUNT
                for index in range(PIXEL_COUNT):
                    x, y = self.geometry[str(index)]
                    dx, dy = x - 0.5, y - 0.5
                    radius = math.sqrt(dx * dx + dy * dy) / math.sqrt(0.5)
                    cell_x, cell_y = round(x * 16), round(y * 11)
                    visible = False
                    if style in ("spiral", "encounter_spiral"):
                        angle = (math.atan2(dy, dx) + 2 * math.pi) % (2 * math.pi)
                        spiral = (radius + 0.28 * angle / (2 * math.pi)) / 1.28
                        visible = spiral <= progress
                        if style == "encounter_spiral" and visible:
                            band = (int((angle / (2 * math.pi) * 6 + radius * 3) * 4) + step // 2) % len(colors)
                            frame[index] = colors[band]
                            continue
                    elif style == "circle":
                        visible = radius <= progress
                    elif style == "blinds":
                        visible = (cell_y % 2 == step % 2) or abs(dy) * 2 <= progress
                    elif style == "checkerboard":
                        visible = ((cell_x + cell_y + step // 2) % 2 == 0) or radius <= progress
                    else:  # Diamond iris
                        visible = abs(dx) + abs(dy) <= progress
                    if visible:
                        band = (cell_x * 3 + cell_y * 5 + step) % len(colors)
                        frame[index] = colors[band % len(colors)]
                self.frame = frame
                set_game_frame(frame)
            await asyncio.sleep(0.04 if style == "encounter_spiral" else 0.06)

    def _transition_is_current(self, generation, source):
        return (self.active and
                ((source == "countdown" and self.phase == "countdown" and generation == self.countdown_generation) or
                 (source == "reveal" and self.phase == "reveal" and generation == self.reveal_generation)))

    async def _finish_round(self):
        auto_reveal_generation = None
        with self.lock:
            if self.phase not in ("write", "draw"):
                return
            self.timer_generation += 1
            round_type = ROUND_TYPES[self.round_index]
            for player_id in self.players:
                owner = self.assignments.get(player_id)
                if owner is None:
                    continue
                item = self.submissions.get(player_id)
                if item is None:
                    item = {"type": round_type, "skipped": True, "author": self.players[player_id]["name"]}
                else:
                    item["author"] = self.players[player_id]["name"]
                self.chains.setdefault(owner, []).append(item)
            self.submissions = {}
            if self.round_index == len(ROUND_TYPES) - 1:
                self.phase = "reveal"
                self.deadline = None
                self.reveal_index = -1
                self.reveal_generation += 1
                auto_reveal_generation = self.reveal_generation
            else:
                ids = list(self.players)
                old = dict(self.assignments)
                self.assignments = {player_id: old[ids[(i - 1) % len(ids)]]
                                    for i, player_id in enumerate(ids)} if ids else {}
                self.round_index += 1
                self.phase = "countdown"
                self.countdown_value = "3"
                self.countdown_generation += 1
                generation = self.countdown_generation
                self.loop.create_task(self._countdown(generation))
            self._display_frame()
        await self.broadcast()
        if auto_reveal_generation is not None and self.loop is not None:
            self.loop.create_task(self._auto_reveal(auto_reveal_generation))

    async def _auto_reveal(self, generation):
        for value in ("3", "2", "1", "GO"):
            started = time.monotonic()
            while time.monotonic() - started < 1:
                with self.lock:
                    if (not self.active or self.phase != "reveal"
                            or generation != self.reveal_generation):
                        return
                    frame = [(0, 0, 0)] * PIXEL_COUNT
                    if value.isdigit():
                        self._draw_round_number(frame, int(value))
                    else:
                        self._draw_go(frame)
                    self.frame = frame
                    set_game_frame(frame)
                await asyncio.sleep(1 / 16)
        for index, owner in enumerate(list(self.chains)):
            with self.lock:
                if (not self.active or self.phase != "reveal"
                        or generation != self.reveal_generation):
                    return
            with self.lock:
                if (not self.active or self.phase != "reveal"
                        or generation != self.reveal_generation):
                    return
                self.reveal_index = index
                self.reveal_events = []
                self.reveal_stage = "prompt"
                self.reveal_drawing_step = -1
            await self._cycle_reveal(owner, generation)
        with self.lock:
            if self.active and self.phase == "reveal" and generation == self.reveal_generation:
                self.reveal_complete = True
                self.reveal_stage = "summary"
                self.reveal_drawing_step = -1
                self._display_frame()
        await self.broadcast()
        await self._summary_slideshow(generation)

    async def _summary_slideshow(self, generation):
        slides = []
        for owner, chain in self.chains.items():
            slides.extend(entry for entry in chain if entry["type"] == "draw" and not entry.get("skipped"))
        if not slides:
            return
        frames = []
        for entry in slides:
            frame = [(0, 0, 0)] * PIXEL_COUNT
            for pixel in entry.get("pixels", []):
                if isinstance(pixel, list) and len(pixel) == 2:
                    index, color = pixel
                    if isinstance(index, int) and 0 <= index < PIXEL_COUNT and tuple(color) in ALLOWED_COLORS:
                        frame[index] = tuple(color)
            frames.append(frame)
        while True:
            for frame in frames:
                for step in range(1, SUMMARY_FADE_STEPS + 1):
                    with self.lock:
                        if (not self.active or self.phase != "reveal" or not self.reveal_complete
                                or generation != self.reveal_generation):
                            return
                        level = step / SUMMARY_FADE_STEPS
                        set_game_frame([tuple(round(channel * level) for channel in pixel) for pixel in frame])
                    await asyncio.sleep(0.05)
                await asyncio.sleep(SUMMARY_SLIDE_HOLD_SECONDS)
                for step in range(SUMMARY_FADE_STEPS - 1, -1, -1):
                    with self.lock:
                        if (not self.active or self.phase != "reveal" or not self.reveal_complete
                                or generation != self.reveal_generation):
                            return
                        level = step / SUMMARY_FADE_STEPS
                        set_game_frame([tuple(round(channel * level) for channel in pixel) for pixel in frame])
                    await asyncio.sleep(0.05)

    async def _cycle_reveal(self, owner, generation):
        chain = list(self.chains[owner])
        drawing_step = -1
        for step, entry in enumerate(chain):
            if entry["type"] == "draw" and not entry.get("skipped"):
                transition = LED_TRANSITIONS[step % len(LED_TRANSITIONS)]
                await self._led_transition(generation, "reveal", transition)
            with self.lock:
                if not self.active or self.phase != "reveal" or generation != self.reveal_generation:
                    return
                if entry["type"] == "draw" and not entry.get("skipped"):
                    drawing_step += 1
                    self.reveal_drawing_step = drawing_step
                    self.reveal_stage = "drawing"
                    self.reveal_events.append({"type": "draw", "author": entry.get("author", "Player"),
                                               "action": "drew"})
                elif entry["type"] == "write":
                    self.reveal_events.append({"type": "write", "author": entry.get("author", "Player"),
                                               "action": "said" if step == 0 else "guessed",
                                               "text": entry.get("text", "No prompt was submitted"),
                                               "skipped": bool(entry.get("skipped"))})
                    self.reveal_stage = "prompt"
                else:
                    self.reveal_stage = "drawing"
                    self.reveal_events.append({"type": "draw", "author": entry.get("author", "Player"),
                                               "action": "did not submit a drawing", "skipped": True})
                self._display_frame()
            await self.broadcast()
            await asyncio.sleep(REVEAL_DRAWING_SECONDS if entry["type"] == "draw" else REVEAL_PROMPT_SECONDS)

    async def handler(self, websocket):
        remote = websocket.remote_address
        try:
            address = ipaddress.ip_address(remote[0]) if remote else None
        except ValueError:
            address = None
        if address is None or not (address.is_private or address.is_loopback or address.is_link_local):
            await websocket.close(code=1008, reason="Pixel Telephone is available on the local network")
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
                    name = str(message.get("name", "")).strip()[:32]
                    pin = str(message.get("pin", ""))
                    token = message.get("token")
                    with self.lock:
                        if not self.active or pin != self.pin:
                            await websocket.send(json.dumps({"type": "error", "error": "PIN is invalid or game is not active"}))
                            continue
                        if isinstance(token, str) and token in self.players:
                            player_id = token
                        elif self.phase != "lobby":
                            await websocket.send(json.dumps({"type": "error", "error": "game already started; new players cannot join"}))
                            continue
                        elif name:
                            player_id = secrets.token_urlsafe(24)
                            self.players[player_id] = {"id": player_id, "name": name, "connected": True}
                            self.chains[player_id] = []
                            self.assignments[player_id] = player_id
                            if self.loop is None:
                                self.loop = asyncio.get_running_loop()
                        else:
                            await websocket.send(json.dumps({"type": "error", "error": "enter a name"}))
                            continue
                        self.players[player_id]["connected"] = True
                        websocket.player_id = player_id
                        self.connections[player_id] = websocket
                        self._display_frame()
                    await websocket.send(json.dumps({"type": "joined", "token": player_id}))
                    await self.broadcast()
                elif player_id in self.players and kind == "begin":
                    if not self.players or player_id != next(iter(self.players)):
                        await websocket.send(json.dumps({"type": "error", "error": "only the first player can start the rounds"}))
                        continue
                    try:
                        self.begin()
                    except ValueError as error:
                        await websocket.send(json.dumps({"type": "error", "error": str(error)}))
                elif player_id in self.players and kind == "submit" and self.phase in ("write", "draw"):
                    item = self._normalize_submission(message)
                    if item is None or player_id in self.submissions:
                        continue
                    with self.lock:
                        self.submissions[player_id] = item
                        self._display_frame()
                        connected = [pid for pid, player in self.players.items() if player["connected"]]
                        complete = bool(connected) and all(pid in self.submissions for pid in connected)
                    await self.broadcast()
                    if complete:
                        await self._finish_round()
        finally:
            if player_id:
                with self.lock:
                    if self.connections.get(player_id) is websocket:
                        self.players[player_id]["connected"] = False
                        self.connections.pop(player_id, None)
                        self._display_frame()
                await self.broadcast()
                await asyncio.sleep(300)
                removed = False
                with self.lock:
                    player = self.players.get(player_id)
                    if player and not player["connected"]:
                        self.players.pop(player_id, None)
                        self._display_frame()
                        removed = True
                if removed:
                    await self.broadcast()

    def _normalize_submission(self, message):
        with self.lock:
            phase = self.phase
        if phase == "write":
            text = message.get("text")
            if not isinstance(text, str) or not text.strip():
                return None
            return {"type": "write", "text": text.strip()[:120]}
        if phase == "draw":
            pixels = message.get("pixels")
            if not isinstance(pixels, list) or len(pixels) > PIXEL_COUNT:
                return None
            clean = []
            for entry in pixels:
                if not isinstance(entry, list) or len(entry) != 2:
                    continue
                index, color = entry
                if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < PIXEL_COUNT:
                    continue
                if not isinstance(color, list) or len(color) != 3 or not all(isinstance(c, int) for c in color):
                    continue
                if tuple(color) in ALLOWED_COLORS:
                    clean.append([index, color])
            return {"type": "draw", "pixels": clean}
        return None

