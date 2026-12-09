# Federated data gateway

[![CI](https://github.com/abin-m/federated-data-gateway/actions/workflows/ci.yml/badge.svg)](https://github.com/abin-m/federated-data-gateway/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/federated-data-gateway)](https://pypi.org/project/federated-data-gateway/)
[![Docker Hub](https://img.shields.io/docker/v/abin002/federated-data-gateway?label=docker&sort=semver)](https://hub.docker.com/r/abin002/federated-data-gateway)
[![License: MIT](https://img.shields.io/github/license/abin-m/federated-data-gateway)](LICENSE)

A service that pulls records from many HTTP APIs into one place, checks them
against a schema, and serves them by role. People with full access see whole
records. Everyone else sees pseudonymous records without identifying fields,
and aggregates that never reveal a group small enough to point at a person.

One YAML file decides the roles, the datasets and where their records come
from. The same code serves patient records from hospitals or readings from
city air sensors. Only the config changes.

## Architecture

```mermaid
flowchart LR
    subgraph sources["Data sources"]
        direction TB
        S1["Hospital A API"]
        S2["Hospital B API"]
    end

    subgraph operator["Operator"]
        direction TB
        CFG["gateway.yaml<br/>roles, datasets, sources"]
        SEC["Secrets<br/>environment variables"]
        CRON["Scheduler<br/>sync_sources"]
    end

    subgraph gateway["Federated data gateway"]
        direction TB
        SYNC["Sync<br/>fetch, map, validate"]
        API["REST API<br/>JWT auth"]
        ACCESS["Access rules<br/>full or anonymized"]
    end

    DB[("PostgreSQL<br/>records as JSONB")]

    subgraph consumers["Consumers"]
        direction TB
        FULL["Full access<br/>e.g. doctors"]
        ANON["Anonymized access<br/>e.g. researchers"]
    end

    S1 -- "HTTPS JSON" --> SYNC
    S2 -- "HTTPS JSON" --> SYNC
    CFG -. "defines" .-> gateway
    SEC -. "credentials" .-> SYNC
    CRON -- "triggers" --> SYNC
    SYNC -- "upsert" --> DB
    DB -- "query" --> ACCESS
    ACCESS --> API
    API -- "whole records" --> FULL
    API -- "pseudonymous records,<br/>suppressed aggregates" --> ANON
```

A sync fetches each source, maps its JSON onto the dataset's fields, and stores
the records that validate. Queries then run against PostgreSQL, so a slow or
offline source never slows a reader down. Every response passes through the
access rules for the caller's role.

[docs/architecture.md](docs/architecture.md) covers the sync and query flows,
the data model and the design decisions.

## What it does

- Pulls records from any JSON API, with a field mapping per source and
  credentials read from the environment.
- Validates every record against typed fields: integer, number, string, date or
  choice.
- Generates filters from the field types, such as `age__gte=40` or
  `diagnosis__icontains=flu`.
- Hides identifying fields from anonymized roles, and gives them keyed
  pseudonymous IDs instead of real ones.
- Aggregates counts, averages, minimums and maximums, and suppresses small
  groups for anonymized roles.
- Logs every sync with its counts and errors.

## Try it locally

You need [uv](https://docs.astral.sh/uv/) and Docker. These steps run the
healthcare example, which syncs from a mock hospital built into the app.

Start PostgreSQL and the app:

```bash
uv sync
export POSTGRES_PASSWORD=gateway DJANGO_DEBUG=true
docker compose up -d db
uv run python manage.py migrate
DJANGO_SUPERUSER_PASSWORD=change-me-admin-pass uv run python manage.py \
  createsuperuser --noinput --email admin@example.com --username admin --role admin
uv run python manage.py runserver
```

In a second terminal, sign in as the admin and sync the mock hospital:

```bash
TOKEN=$(curl -s localhost:8000/api/login/ -H 'Content-Type: application/json' \
  -d '{"email": "admin@example.com", "password": "change-me-admin-pass"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access"])')

curl -s -X POST localhost:8000/api/datasets/patients/sources/mock-hospital/sync/ \
  -H "Authorization: Bearer $TOKEN"
```

The sync fetches 3 records, stores 2 and rejects 1, whose age is `"unknown"`.
Query them as the admin, who has full access:

```bash
curl -s "localhost:8000/api/datasets/patients/records/?age__gte=40" \
  -H "Authorization: Bearer $TOKEN"
```

Now sign up as a researcher and run the same query. The records come back
without names or patient IDs, with a pseudonymous `id` in place of the real one:

```bash
curl -s localhost:8000/api/signup/ -H 'Content-Type: application/json' \
  -d '{"email": "researcher@example.com", "password": "change-me-research", "role": "researcher"}'

RTOKEN=$(curl -s localhost:8000/api/login/ -H 'Content-Type: application/json' \
  -d '{"email": "researcher@example.com", "password": "change-me-research"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access"])')

curl -s localhost:8000/api/datasets/patients/records/ -H "Authorization: Bearer $RTOKEN"
```

Ask the researcher's question as an aggregate. With only 2 records, the result
is below the example's minimum group size of 5, so it is suppressed:

```bash
curl -s "localhost:8000/api/datasets/patients/aggregate/?group_by=gender" \
  -H "Authorization: Bearer $RTOKEN"
# {"count":null,"suppressed":true}
```

The Django admin at <http://localhost:8000/admin/> shows the records, the sync
runs and the users.

## Use your own data

Write a config file for your datasets and sources, and point
`GATEWAY_CONFIG_PATH` at it. [docs/configuration.md](docs/configuration.md)
explains every option, and [federated_gateway/examples/](federated_gateway/examples/) has two complete configs.
`python manage.py check` tells you if the config is wrong.

## Install a release

Each release is published as a Python package and a container image:

```bash
pip install federated-data-gateway        # gives the federated-gateway command
docker pull abin002/federated-data-gateway
```

`federated-gateway serve` starts the API, and `federated-gateway migrate`,
`sync_sources` or any other Django management command works the same way.

## Deploy it

The gateway ships as a container image. `docker compose up --build` runs it in
production mode with PostgreSQL, after you fill in `.env` from `.env.example`.
[docs/operations.md](docs/operations.md) covers the settings, scheduled syncs,
health checks, scaling and the security defaults.

## Work on it

```bash
uv run tox    # format, lint, type checks and tests, as CI runs them
```

The tests need the local PostgreSQL from `docker compose up -d db`. CI runs the
same checks against a PostgreSQL service container and builds the image on
every push. [CONTRIBUTING.md](CONTRIBUTING.md) covers branches, commit messages
and pull requests.

## Docs

| Page | Read it to |
|---|---|
| [Architecture](docs/architecture.md) | Understand how syncs and queries work, and why |
| [Configuration](docs/configuration.md) | Define roles, datasets and sources |
| [API](docs/api.md) | Call each endpoint |
| [Operations](docs/operations.md) | Deploy, schedule syncs and run the service |
| [Releasing](docs/releasing.md) | Publish a new version to PyPI and Docker Hub |

Built with Django 5.2, Django REST Framework, PostgreSQL 17, pydantic, uv and
Docker.

## License

MIT. See [LICENSE](LICENSE).
