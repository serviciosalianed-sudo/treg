# Deploy your own registry on Dokploy

Use `docker-compose.yml` here (Compose type, repository root as source) or the root `Dockerfile` as an
Application. The image runs `python -m treg upgrade` and then the server on `$PORT` (default 18790).

Variables to set in the Dokploy environment (never commit values):

| Variable | Notes |
|---|---|
| `TREG_DB_PASSWORD` | Password for the bundled Postgres service. |
| `TREG_SECRET_KEY` | Fernet key that encrypts stored credentials. Generate once with `python -m treg keygen` and keep a copy: losing it makes stored credentials unreadable. |
| `TREG_SESSION_SECRET` | Long random string that signs dashboard sessions. |
| `TREG_PUBLIC_URL` | The public https address of the dashboard. |
| Sign-in | At least one door is needed to open the dashboard: `TREG_GITHUB_CLIENT_ID`/`_SECRET`, `TREG_GOOGLE_CLIENT_ID`/`_SECRET`, or `TREG_RESEND_API_KEY` + `TREG_EMAIL_FROM`. |

Apps on the same `dokploy-network` reach it at `http://treg:18790`. Publish a domain only if you want the
dashboard reachable from a browser. After signing in, add the provider credentials in the dashboard and create
an agent token for each app that will call it; apps send it in the `x-treg-token` header.
