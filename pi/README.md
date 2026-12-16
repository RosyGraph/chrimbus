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
- `POST /parade` — plays every `web/src/examples/*.json` animation once in
  filename order, then leaves the strip off. Returns the number of examples
  queued. `/stop` or another playback request can interrupt the parade.
- `GET /status` — returns `{"status":"idle|queued|playing|diagnostic|stopping", "current": ...}`.

Example:

```sh
curl -H "Authorization: Bearer $CHRIMBUS_PI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"example":"twink","brightness":0.6}' \
  http://raspberrypi.local:8765/pattern
```
