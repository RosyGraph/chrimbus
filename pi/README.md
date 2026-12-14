# Raspberry Pi control server

`control_server.py` is a prototype for controlling the LED strip over the local
network. A single playback worker owns the NeoPixel device; HTTP request
threads only queue patterns or signal playback to stop.

## Run

Create a random token of at least 32 characters and start the server from the
`pi/` directory:

```sh
export CHRIMBUS_PI_API_KEY="$(openssl rand -hex 32)"
./run-control-server.sh
```

The server listens on port `8765` on all interfaces by default. Set
`CHRIMBUS_PI_HOST` or `CHRIMBUS_PI_PORT` before launching to change that.
Requests use plain HTTP, so use this on a trusted local network and do not
forward the port from the internet. mDNS advertisement can be added separately;
it should publish the host and port, never the API token.

## API

Every endpoint requires `Authorization: Bearer <token>`.

- `POST /pattern` with `{"example":"twink", "brightness":0.6}` starts a JSON
  example from `web/src/examples/`. Name matching ignores case and accepts a
  substring; exact names win, and ambiguous substrings return the matching
  names. The brightness is optional, ranges from `0` to `1`, and defaults to
  `0.6`. If another pattern is playing, it is replaced at the next frame
  boundary.
- `POST /stop` stops playback at the next frame boundary and clears queued work.
- `GET /status` returns `{"status":"idle|queued|playing|stopping", "current": ...}`.

Example:

```sh
curl -H "Authorization: Bearer $CHRIMBUS_PI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"example":"basic","brightness":0.6}' \
  http://chrimbus-pi.local:8765/pattern
```
