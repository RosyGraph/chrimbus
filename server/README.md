# Railway deployment

Railway builds and starts the Go service from the repository root using the
root `Dockerfile`. The server listens on Railway's `PORT` variable and uses
port `8080` when `PORT` is unset.

To persist the SQLite queue across deployments, attach a Railway volume at
`/data` and set `CHRIMBUS_DB_PATH=/data/chrimbus.db`. Set the service healthcheck
path to `/health`, and configure `CHRIMBUS_API_KEY`, `CHRIMBUS_PI_API_KEY`,
and `CHRIMBUS_API_KEY_PEPPER` as separate Railway secrets. The pepper must be
at least 32 characters, unique, and kept stable with the persistent database;
it encrypts issued API keys and pending claim tokens.

## Pattern queue API

`POST /pattern` requires `Authorization: Bearer <CHRIMBUS_API_KEY>`.
`GET /pattern` requires `Authorization: Bearer <CHRIMBUS_PI_API_KEY>`; keep
this key only on the Pi.

- `POST /pattern` accepts an animation JSON document and queues it, returning
  `201 Created` when accepted.
- `GET /pattern` returns and claims the oldest queued animation as JSON, or
  `204 No Content` when the queue is empty. Claimed entries remain in SQLite
  for history and no longer count toward the queue limit.

The Pi can poll for the next animation with:

```sh
curl -i -H "Authorization: Bearer $CHRIMBUS_PI_API_KEY" \
  https://api.chrimbus.rosygraph.com/pattern
```

Without the volume and database path setting, SQLite uses `chrimbus.db` in the
container's working directory, which is ephemeral on Railway.

## Optional public submission gallery

The web player lists `web/src/examples/*.json` at build time. **Open JSON**
adds files only to the current browser tab. Neither feature needs the server.

To also show submissions, the host can opt in to **public read access to every
stored animation**, including the existing history, future submissions and
patterns still waiting in the queue. Leave this disabled if any of those
should stay private.

1. Set `CHRIMBUS_PUBLIC_GALLERY=true` on the Go server and restart it. By
   default the routes below do not exist.
2. Build the web player with `VITE_CHRIMBUS_GALLERY_URL` set to the full
   gallery URL, for example `https://api.chrimbus.rosygraph.com/gallery`.
   Without that URL, the Submissions tab stays hidden. Keep API keys out
   of the web build.

The public endpoints allow cross-origin reads and never claim a pattern.

- `GET /gallery` returns up to 50 items with `id` and `claimed`, newest first.
  When the response includes `next`, use `GET /gallery?before=<next>` for
  the following page. A claim means the Pi fetched a pattern. Playback
  might still be pending.
- `GET /gallery/{id}` returns one animation in the same format as the player.
  The database stores no filename, so the player labels submissions by ID.

Unsetting the server flag and restarting disables both public routes. The
authenticated `/pattern` routes are independent of the gallery.

## API user issuance

The Pi admin panel proxies user management to the API service using the Pi
key. Set `CHRIMBUS_API_ADMIN_URL` on the Pi if the admin API is not at
`https://api.chrimbus.rosygraph.com/admin/users`. The API service stores the
user, encrypted key, and one-time claim token in SQLite. Claim links default to
`https://chrimbus.rosygraph.com/api/claim/<token>`; set
`CHRIMBUS_CLAIM_BASE_URL` if the public hostname differs.

`POST /api/claim/{token}` is public. It returns the API key as plain text once,
then invalidates the token. Tokens expire after 24 hours. The Pi-key-protected
`GET /admin/users`, `POST /admin/users` (`{"username":"..."}`), and
`DELETE /admin/users/{id}` endpoints support the local Pi admin panel. User
keys do not authenticate any consumer endpoints yet.
