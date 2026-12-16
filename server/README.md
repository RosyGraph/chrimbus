# Railway deployment

Railway builds and starts the Go service from the repository root using the
root `Dockerfile`. The server listens on Railway's `PORT` variable and uses
port `8080` when `PORT` is unset.

To persist the SQLite queue across deployments, attach a Railway volume at
`/data` and set `CHRIMBUS_DB_PATH=/data/chrimbus.db`. Set the service healthcheck
path to `/health`, and configure `CHRIMBUS_API_KEY` and `CHRIMBUS_PI_API_KEY`
as separate Railway secrets.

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
