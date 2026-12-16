# Railway deployment

Railway builds and starts the Go service from the repository root using the
root `Dockerfile`. The server listens on Railway's `PORT` variable and uses
port `8080` when `PORT` is unset.

To persist the SQLite queue across deployments, attach a Railway volume at
`/data` and set `CHRIMBUS_DB_PATH=/data/chrimbus.db`. Set the service healthcheck
path to `/health`, and configure `CHRIMBUS_API_KEY` as a Railway secret.

Without the volume and database path setting, SQLite uses `chrimbus.db` in the
container's working directory, which is ephemeral on Railway.
