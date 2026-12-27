# Deploy your own registry on Dokploy (internal gateway)

Use `docker-compose.yml` here (Compose type, repository root as source) or the root `Dockerfile` as an
Application. The image runs `python -m treg upgrade` and then the server on `$PORT` (default `18790`).

## Internal address (no public domain)

- Docker network: `dokploy-network` (external)
- Alias: `treg`
- Port: `18790`
- Internal URL: **`http://treg:18790`**
- Healthcheck: `GET http://treg:18790/salud` (never exposes keys)

Do **not** publish host ports or attach a public domain unless explicitly approved.

## Safe defaults

- `TREG_DRY_RUN=true` by default: `/call/*` validates auth and spend caps, never calls external paid APIs, and returns `dry_run: true` with `costo_real_usd: "0.0000"`.
- Copy variable names from `.env.example` into Dokploy → Environment; never commit real values.
- See [`docs/ALIHANED-TREG.md`](../../docs/ALIHANED-TREG.md) for endpoints, provider mapping, spend caps, and license details.
