# Operations

This page covers running the gateway in production: deploying it, keeping its
data fresh, and knowing when it is unhealthy.

## Deployment

```mermaid
flowchart LR
    U["Clients"] -- "HTTPS" --> P["Reverse proxy<br/>TLS termination"]
    P -- "HTTP :8000" --> API["api<br/>gunicorn, non-root"]
    M["migrate<br/>one-off job"] -- "schema" --> DB[("db<br/>PostgreSQL 17")]
    API --> DB
    CFG["Config file<br/>mounted read-only"] -.-> API
    ENV[".env<br/>secrets"] -.-> API
    ENV -.-> M
    P -. "health check<br/>/healthz/" .-> API
```

The image runs gunicorn as an unprivileged user and serves its own static
files. Put a reverse proxy or load balancer in front to terminate TLS. The app
trusts its `X-Forwarded-Proto` header, and redirects plain HTTP to HTTPS.

To run the stack with Docker Compose:

1. Copy `.env.example` to `.env`. Generate `DJANGO_SECRET_KEY` and
   `ANONYMIZATION_KEY` with
   `python -c "import secrets; print(secrets.token_urlsafe(50))"`, and set
   `POSTGRES_PASSWORD`.
2. Choose a config. The image includes [federated_gateway/examples/](../federated_gateway/examples/), so
   `GATEWAY_CONFIG_PATH=examples/healthcare.yaml` works as it is. For your own
   file, add `volumes: ["./gateway.yaml:/app/config/gateway.yaml:ro"]` to the
   `api` service and set `GATEWAY_CONFIG_PATH=config/gateway.yaml`.
3. Run `docker compose up -d --build`.

Compose starts PostgreSQL, runs migrations as a one-off `migrate` service, and
starts the API only after they succeed. On Kubernetes, run migrations the same
way, as a Job or a pre-upgrade hook, before the new pods start.

Create the first admin inside the container:

```bash
docker compose exec api python manage.py createsuperuser
```

## Settings

The app refuses to start in production if any required setting is missing.

| Variable | Default | Meaning |
|---|---|---|
| `DJANGO_SECRET_KEY` | required | Signs sessions and tokens |
| `ANONYMIZATION_KEY` | required | Keys the pseudonyms. Changing it changes every pseudonym |
| `DATABASE_URL` | required | A PostgreSQL URL, such as `postgres://user:pass@host:5432/db` |
| `GATEWAY_CONFIG_PATH` | required | The YAML config file |
| `DJANGO_ALLOWED_HOSTS` | none | Comma-separated host names the app answers to. Without it, every request gets 400 |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | none | Origins allowed to post to the Django admin, such as `https://gateway.example.org` |
| `CORS_ALLOWED_ORIGINS` | none | Browser origins allowed to call the API |
| `DJANGO_SECURE_SSL_REDIRECT` | `true` | Set `false` only if the proxy already redirects to HTTPS |
| `DJANGO_HSTS_SECONDS` | `31536000` | How long browsers must use HTTPS |
| `DJANGO_HSTS_PRELOAD` | `false` | Opt the domain into browsers' HTTPS preload lists |
| `SOURCE_URL_REQUIRE_HTTPS` | `true` | Refuse to sync from `http` sources |
| `ENABLE_MOCK_SOURCE` | `false` | Serve the demo source at `/api/mock-source/` |
| `THROTTLE_ANON`, `THROTTLE_USER`, `THROTTLE_AUTH` | `60/min`, `600/min`, `10/min` | Request limits |
| `DATABASE_CONN_MAX_AGE` | `60` | Seconds to keep a database connection open |
| `LOG_LEVEL` | `INFO` | Log level for the app's logs |
| `DJANGO_DEBUG` | `false` | Development mode. Never set it in production |

Source credentials are also environment variables, named in the config's
`headers_from_env`.

## Keeping data fresh

Records are as current as the last sync. Run every source's sync on a schedule:

```bash
docker compose exec api python manage.py sync_sources            # every dataset
docker compose exec api python manage.py sync_sources patients   # one dataset
```

Run it from cron, a systemd timer or a Kubernetes CronJob. It exits non-zero if
any source fails, so the scheduler can alert on it. Every run is logged as a
sync run, which the Django admin and `GET /api/datasets/{dataset}/sources/`
show with its counts and error.

A sync that fails changes no records. A sync that rejects some records still
succeeds, and logs a warning with the count. A rising rejected count usually
means a source changed its format.

## Health and logs

`GET /healthz/` returns 200 when the app can reach its database, and 503 when
it can't. It needs no token and is never throttled or redirected. The image's
Docker health check calls it.

The app logs to stdout, one line per event, and gunicorn logs every request.
Failed and partly rejected syncs log at `WARNING`.

## Scaling

The API holds no state between requests, so you can run more replicas behind
the proxy. Two things change when you do:

- Request limits are counted in each process's memory. Add a shared cache, such
  as Redis, under `CACHES` in the settings, so limits apply across replicas.
- Run `sync_sources` from one place only, so two syncs of a source don't
  overlap.

## Security defaults

- Every endpoint except signup, login, token refresh and `/healthz/` needs a
  token. Roles and dataset access come from the config.
- Passwords are at least 12 characters and checked against common passwords.
  Auth endpoints are rate-limited.
- Production enables HSTS, secure cookies, HTTPS redirects and
  `X-Frame-Options: DENY`, and passes `manage.py check --deploy`.
- The API only renders JSON in production, so it exposes no browsable pages.
- The container runs as a non-root user, from a base image pinned by digest.
- Syncs don't follow redirects and, by default, call only `https` sources.
- Anonymized roles get keyed pseudonyms, and aggregates suppress small groups.
  See [architecture.md](architecture.md#design-decisions) for why.
