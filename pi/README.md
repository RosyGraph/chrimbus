# Pi HTTP API

Base URL: `http://<pi-host>:8765`. All endpoints require
`Authorization: Bearer <CHRIMBUS_PI_API_KEY>`.

- `POST /pattern` — JSON body: `{"example":"twink","brightness":0.6}`.
  Example names match case-insensitive substrings; exact names take priority.
  Unknown names return `404`; ambiguous names return `409` with matches.
  Brightness is optional, from `0` to `1`, and defaults to `0.6`. Starting a
  pattern replaces the current one at the next frame boundary.
- `POST /stop` — stops playback at the next frame boundary and clears queued
  patterns. Returns `{"status":"idle"}` or `{"status":"stopping"}`.
- `POST /diagnostic` — runs the 250-pixel diagnostic, holding each pixel for
  0.5 seconds, then leaves the strip off.
- `POST /parade` — repeatedly plays every `web/src/examples/*.json` animation
  in filename order until stopped or replaced. Returns the number of examples
  queued.
- `POST /skip` — during a parade, skips the current example at the next frame
  boundary and advances to the next one. Returns `409` if no parade is playing.
- `POST /report` — records the current example and UTC timestamp in
  `pi/reports.txt`, then returns both values. The file is created when the
  first report is submitted.
- `GET /status` — returns `{"status":"idle|queued|playing|diagnostic|stopping", "current": ...}`.

Example:

```sh
curl -H "Authorization: Bearer $CHRIMBUS_PI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"example":"twink","brightness":0.6}' \
  http://raspberrypi.local:8765/pattern

curl -X POST -H "Authorization: Bearer $CHRIMBUS_PI_API_KEY" \
  http://raspberrypi.local:8765/report
```
