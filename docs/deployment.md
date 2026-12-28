---
owns: How the API is built, checked, deployed and looked after in production.
not:  What the variables mean inside the app (configuration.md) · local development (../README.md)
code: Dockerfile, docker-compose.yml, .github/workflows/**, scripts/deploy.py, scripts/release.py
---

# Deployment

Production is `https://sync-mate-api-ws.zebaro.dev`: a Cloudflare Tunnel on the host → `127.0.0.1:APP_PORT` →
the container `sync-mate-api-ws`.

## Checks

`python scripts/gate.py --strict` is every check, and CI runs the same command on each push to `main`
(the check named `Gate`). `protocol.yml` also compares the WebSocket messages with the extension's `main`.

## Release

One version, in `pyproject.toml`; the app and `/health` read it from there. A pushed `vX.Y.Z` tag deploys:

1. waits for a green `Gate` on the tag's commit;
2. builds `ghcr.io/zebaro24/sync-mate-api-ws:X.Y.Z` (and `latest`);
3. copies `docker-compose.yml` and a fresh env file to `/srv/sync-mate/sync-mate-api-ws`, then `up -d`;
4. waits for the healthcheck and for `/health` to report `X.Y.Z` — otherwise the previous version comes back;
5. publishes the GitHub Release from the CHANGELOG section.

Rooms live in memory: **every deploy closes the open ones**.

## One product, two repos

The API and Sync-Mate-Bot share the compose project `sync-mate`, so the bot calls
`http://sync-mate-api-ws:8000` inside the network. Never run `--remove-orphans` there: each repo sees the
other's container as an orphan.

## GitHub environment `prod`

| Name | Kind | What |
| --- | --- | --- |
| `SERVER_SSH_KEY` | secret | the deploy user's private key |
| `REZKA_LOGIN`, `REZKA_PASSWORD` | secret | the Rezka account |
| `REZKA_ACCOUNT_TOKEN` | secret | equals the bot's `SYNC_MATE_API_TOKEN` |
| `SERVER_HOST`, `SERVER_USER`, `SERVER_KNOWN_HOSTS` | variable | how CD reaches the server |
| `APP_PORT` | variable | the port on `127.0.0.1` the tunnel points at |

Without the three `REZKA_*` values the API works, and video endpoints answer guests only.
Up to v0.2.6 the compose file lay in `/srv/sync-mate` itself and used `SERVER_PORT` and `SSH_PRIVATE_KEY`:
do not redeploy those tags.
