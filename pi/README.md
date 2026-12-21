# Pi HTTP API

The control server plays the local `v0-twinkly_snow` animation as a fallback
while waiting for Railway patterns. It polls the Railway queue every five
seconds during fallback playback. Each retrieved animation plays once, then
the fallback resumes if the queue is empty. Set `CHRIMBUS_PI_API_KEY` to the
Pi-only Railway key; the same key continues to authenticate the WLAN endpoints.
The Railway URL defaults to `https://api.chrimbus.rosygraph.com/pattern` and
can be overridden with `CHRIMBUS_RAILWAY_PATTERN_URL`.

Optional `CHRIMBUS_PI_START_TIME` and `CHRIMBUS_PI_STOP_TIME` variables schedule
the active window in the Pi's local time, using 24-hour `HH:MM` values. Set
both or neither. Overnight windows are supported; when neither is set, the Pi
is active all day. Outside the window, playback and Railway polling stop, and
local pattern, diagnostic, and parade requests return `503`. The HTTP server
stays running.

For example, add these to the Pi's `.env` to keep the display active from
7:00 AM until 10:00 PM:

```sh
CHRIMBUS_PI_START_TIME=07:00
CHRIMBUS_PI_STOP_TIME=22:00
```

Base URL: `http://<pi-host>:8765`. All endpoints require
`Authorization: Bearer <CHRIMBUS_PI_API_KEY>`.

Open `http://<pi-host>:8765/admin` from the local network for the WLAN admin
panel. The browser asks for HTTP Basic credentials: username `chrimbus`, and
the `CHRIMBUS_PI_API_KEY` as the password. The panel can select and start a
pattern, black out the display, run the parade, and set active hours in the
Pi's local timezone. Leave both schedule fields blank to run all day. Saved
hours persist in `pi/admin-schedule.json` and take precedence over the
environment schedule; remove that file to return to the environment values.

The local admin panel also lets you issue API keys, copy a POST command for
someone to claim a key, and remove a user. Claim commands work once and expire
after 24 hours. Generated keys are not yet accepted by API endpoints.

## Pictionary MVP

The Pi control service starts a local-network Pictionary page on port `8766`
and its WebSocket listener on port `8767` by default. Set `CHRIMBUS_GAME_HOST`,
`CHRIMBUS_GAME_PORT`, or `CHRIMBUS_GAME_WS_PORT` to change the bind address or
ports. Install the Pi project dependencies to include the `websockets` and
`segno` packages. Add one holiday prompt per line to
`pi/pictionary-prompts.txt`.

From the admin panel, use **Start new game** to create a new six-digit PIN, or
**End game** to stop the round. Starting again invalidates the old PIN. The
panel shows the player URL (`http://<pi-host>:8766/`) and active PIN. Players
can scan the QR code to open the game page with its PIN filled in, then enter
their name to join. The first player draws while others guess aloud. The
drawer selects who got it right to award one point and pass the turn. Player
tokens restore a session after a
phone reconnects; disconnected players remain in the roster for five minutes.
The game page uses the surface site's shared styling and shows a subtle
disconnect control after joining.

The page and WebSocket use separate ports (`8766` and `8767`). The canvas shows
the 250 LED positions at the display’s aspect ratio; the drawer can tap or drag
across pixels, choose from five colors, and erase pixels.
Guesses are spoken aloud. The drawer awards a point to the player who guessed,
or advances without a point when nobody guesses. Updates are sent to the LED
playback worker. This first version keeps state in memory, so a Pi service
restart ends the game. If the game page is opened from an HTTPS admin
page, it is a separate top-level HTTP link to the Pi and may need the browser's
usual local-network access permission.

## Pixel Telephone

The admin panel can start Pixel Telephone, show its PIN and QR code, reveal
each chain, or end the game. After at least two players join, the first player
in the lobby can start the timed rounds from their phone; the admin panel can
also start them. Only one Pi game runs at a time. Pixel Telephone has five phases:
write a prompt, draw it, describe that drawing, draw the description, then
describe that drawing. Writing lasts 30 seconds and drawing 60 seconds, each
preceded by a 3, 2, 1, GO countdown.
A round advances early when every
connected player submits. Each phone receives only its assigned chain entry
until reveal. During the lobby, LEDs show the connected-player count; during
rounds, large thin timer digits use a moving rainbow. One submission indicator
per player remains visible. The transition after GO cycles through a Gen 1
encounter spiral that sweeps out and back in, a circular iris, the `rg_bars`
animation, checkerboard, Venetian blinds, diamond, and a simpler spiral wipe.
After the last phase, the LED reveal starts
automatically after a 3, 2, 1, GO countdown and plays every chain in order.
During reveal, drawings stay on the LEDs through prompt steps; transitions
play only when a new drawing appears. Each prompt and drawing stays on screen
for 3 and 8 seconds respectively. Phones show the active chain’s actions during
playback: the starter said a quoted prompt, each player drew, and later writers
guessed with quoted prompts; earlier actions are muted. After all chains finish,
phones show the complete summary with drawings. The LEDs then loop over the
drawings in reveal order, fading each in and out.

- `POST /pattern` — JSON body: `{"example":"twink","brightness":0.6}`.
  Example names match case-insensitive substrings; exact names take priority.
  Unknown names return `404`; ambiguous names return `409` with matches.
  Brightness is optional, from `0` to `1`, and defaults to `0.6`. Starting a
  pattern replaces the current one at the next frame boundary.
- `POST /stop` — stops playback at the next frame boundary, clears Pi-local
  commands, and keeps the fallback off. A new submitted pattern or the next
  active schedule window resumes playback. Patterns already queued on Railway
  are retained and may play after the stop. Returns `{"status":"idle"}` or
  `{"status":"stopping"}`.
- `POST /diagnostic` — runs the 250-pixel diagnostic, holding each pixel for
  0.5 seconds, then leaves the strip off.
- `POST /parade` — repeatedly plays every `web/src/examples/*.json` animation
  in filename order until stopped or replaced. Returns the number of examples
  queued.
- `POST /skip` — during a parade, advances to the next example; during Railway
  playback, ends the current animation so the Pi can fetch the next queued one.
  Both actions happen at the next frame boundary. Returns `409` if nothing can
  be skipped.
- `POST /report` — records the current example and UTC timestamp in
  `pi/reports.txt`, then returns both values. The file is created when the
  first report is submitted.
- `GET /status` — returns playback `status`, `current` example, and `mode` (`pattern`, `fallback`, `remote`, `parade`, `diagnostic`, or null).
- `GET /examples` — lists local example names for the admin panel (local network only).
- `GET /schedule` and `POST /schedule` — read or save active hours as
  `{"start":"HH:MM","end":"HH:MM"}`; both fields may be empty for all-day
  playback. These admin endpoints are local-network only.

Example:

```sh
curl -H "Authorization: Bearer $CHRIMBUS_PI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"example":"twink","brightness":0.6}' \
  http://raspberrypi.local:8765/pattern

curl -X POST -H "Authorization: Bearer $CHRIMBUS_PI_API_KEY" \
  http://raspberrypi.local:8765/report
```
