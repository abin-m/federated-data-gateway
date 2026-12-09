# Federated data gateway

A Django REST Framework service that pulls records from many HTTP sources, checks
them against a schema, and serves them by role. Roles with full access see whole
records. Roles with anonymized access see pseudonymous IDs, never see identifying
fields, and get aggregates with small groups left out.

One YAML file defines everything that varies between deployments: the roles,
the datasets and their fields, and where each dataset's records come from.
`examples/healthcare.yaml` pulls patient records from hospitals.
`examples/air-quality.yaml` pulls sensor readings from a city network. The code
has nothing specific to either.

## The config

```yaml
roles: [admin, doctor, researcher, official]
admin_roles: [admin]                  # see every dataset in full, sync sources
signup_roles: [researcher, official]  # roles anyone can sign up for

datasets:
  patients:
    title: Patient records
    record_id_field: patient_id
    identifiable_roles: [doctor]
    anonymized_roles: [researcher, official]
    min_group_size: 5
    fields:
      patient_id: {type: string, identifying: true}
      age: {type: integer}
      gender: {type: choice, choices: [male, female, other]}
    sources:
      city-hospital:
        name: City Hospital
        url: https://city-hospital.example/api/records
        records_path: data.records              # where the list sits in the response
        headers_from_env:
          Authorization: CITY_HOSPITAL_TOKEN    # value read from this variable
        field_map:                              # dataset field: path in a source record
          patient_id: id
          age: patient.age
          gender: patient.sex
```

Field types are `integer`, `number`, `string`, `date` and `choice`. A field is
required unless it sets `required: false`.

`python manage.py check` validates the config, so a bad config stops a deploy.
Config files hold no secrets: a source's credentials come from the environment
variables that `headers_from_env` names.

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and Docker.

```bash
uv sync
POSTGRES_PASSWORD=gateway docker compose up -d db   # PostgreSQL on localhost:55432
export DJANGO_DEBUG=true
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

`DJANGO_DEBUG=true` uses placeholder keys, the local database and
`examples/healthcare.yaml`. It also turns on `/api/mock-source/`, which the
healthcare example syncs from. Never set it in production.

To run the checks CI runs (format, lint, types and tests against PostgreSQL):

```bash
uv run tox
```

## Deploy

The app runs as a container behind a reverse proxy that terminates TLS.

1. Copy `.env.example` to `.env` and fill in the secrets.
2. Point `GATEWAY_CONFIG_PATH` at your config file, and mount it into the container.
3. Run `docker compose up --build`. This starts PostgreSQL, applies migrations,
   then starts the API on port 8000.

The app refuses to start in production without `DJANGO_SECRET_KEY`,
`ANONYMIZATION_KEY`, `DATABASE_URL` and `GATEWAY_CONFIG_PATH`.

Run `python manage.py sync_sources` on a schedule to pull from every source. It
exits non-zero if any source fails.

`GET /healthz/` returns 200 when the app can reach its database.

Throttling counts requests in each process's memory. If you run more than one
replica, configure a shared cache such as Redis in `CACHES`.

## API

All endpoints except signup, login, token refresh and `/healthz/` need an
`Authorization: Bearer <access token>` header. A dataset the caller has no
access to returns 404.

| Endpoint | Who | What |
|---|---|---|
| `GET /api/datasets/` | any role | Datasets you can see, with fields and filters |
| `GET /api/datasets/{dataset}/` | any role with access | One dataset |
| `GET /api/datasets/{dataset}/records/` | any role with access | Records, filtered and paginated |
| `POST /api/datasets/{dataset}/records/` | full access | Create a record: `{"data": {...}}` |
| `GET`, `PUT`, `PATCH`, `DELETE /api/datasets/{dataset}/records/{id}/` | full access | One record |
| `GET /api/datasets/{dataset}/aggregate/` | any role with access | Counts and metrics |
| `GET /api/datasets/{dataset}/sources/` | admin | Sources and their last sync |
| `POST /api/datasets/{dataset}/sources/{source}/sync/` | admin | Pull from one source now |

### Filters

Each field gives these query parameters. Anonymized roles cannot use identifying
fields. An unknown parameter or a bad value returns 400.

| Type | Parameters |
|---|---|
| `integer`, `number`, `date` | `age=30`, `age__gte=30`, `age__lte=60` |
| `string` | `diagnosis=flu` (any case), `diagnosis__icontains=flu` |
| `choice` | `gender=female` |

### Aggregates

`GET /api/datasets/patients/aggregate/?gender=female&group_by=diagnosis&avg=age`

```json
{
  "count": 120,
  "avg": {"age": 47.2},
  "groups": [{"value": "Flu", "count": 64, "avg": {"age": 51.0}}],
  "suppressed_groups": 3
}
```

`avg`, `min` and `max` take a comma-separated list of numeric fields. For
anonymized roles, any group smaller than the dataset's `min_group_size` is left
out and counted in `suppressed_groups`. If the whole result is smaller, the
response is `{"count": null, "suppressed": true}`.

### Anonymized records

Anonymized roles get each record's `id` as an HMAC of its dataset, source and
record ID, keyed with `ANONYMIZATION_KEY`. The same record keeps the same `id`
across requests. Changing the key changes every `id`.

### Syncing

A sync fetches the source, maps each record through `field_map`, and checks it
against the dataset's fields. It creates or updates the valid records and counts
the rest as rejected. Syncs never follow redirects. Unless
`SOURCE_URL_REQUIRE_HTTPS=false`, they only call `https` URLs. Each sync is
stored as a `SyncRun`, which the admin and the sources endpoint show.

### Authentication

| Endpoint | Body | Returns |
|---|---|---|
| `POST /api/signup/` | `email`, `password`, `role` | 201 |
| `POST /api/login/` | `email`, `password` | `access`, `refresh` |
| `POST /api/token/refresh/` | `refresh` | new `access` and `refresh` |
| `POST /api/logout/` | `refresh` | 200, and the refresh token stops working |

Users can sign up only for the config's `signup_roles`. An admin gives other
roles in the Django admin at `/admin/`. Passwords need at least 12 characters.
Access tokens last 20 minutes and refresh tokens 1 day. Auth endpoints allow 10
requests a minute from each client.

## License

MIT.
