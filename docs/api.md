# API

Every endpoint takes and returns JSON. Send the access token from login as
`Authorization: Bearer <token>` on every request except signup, login, token
refresh and `/healthz/`.

The examples use the healthcare config in
[examples/healthcare.yaml](../federated_gateway/examples/healthcare.yaml).

## Authentication

| Endpoint | Body | Returns |
|---|---|---|
| `POST /api/signup/` | `email`, `password`, `role` | 201 |
| `POST /api/login/` | `email`, `password` | `access` and `refresh` tokens |
| `POST /api/token/refresh/` | `refresh` | A new `access` and `refresh` |
| `POST /api/logout/` | `refresh` | 200. The refresh token stops working |

Signup accepts only the config's `signup_roles`, and passwords of at least 12
characters that aren't common. Access tokens last 20 minutes and refresh tokens
1 day. Each refresh returns a new refresh token and revokes the old one, so a
stolen refresh token works at most once.

## Datasets

`GET /api/datasets/` lists the datasets you can see, with your access, the
fields you can see and the filters you can use:

```json
{
  "datasets": [
    {
      "slug": "patients",
      "title": "Patient records",
      "description": "Diagnoses reported by each hospital.",
      "access": "anonymized",
      "record_id_field": null,
      "fields": {"age": {"type": "integer"}, "gender": {"type": "choice", "choices": ["male", "female", "other"]}},
      "filters": [{"param": "age__gte", "field": "age", "lookup": "gte", "type": "integer"}],
      "min_group_size": 5
    }
  ]
}
```

`GET /api/datasets/{dataset}/` returns one of these. A dataset you have no
access to returns 404.

## Records

`GET /api/datasets/{dataset}/records/` lists records, 50 to a page. Use `page`,
and `page_size` up to 500. Add filters as query parameters.

With full access, each record shows its real ID and every field:

```json
{"id": 1, "record_id": "P1", "source": "mock-hospital",
 "data": {"patient_id": "P1", "name": "Alice Example", "age": 45, "gender": "female", "diagnosis": "Flu"},
 "created_at": "2026-12-09T07:21:28Z", "updated_at": "2026-12-09T07:21:28Z"}
```

With anonymized access, `id` is a pseudonym and identifying fields are gone:

```json
{"id": "3dd3d433…", "source": "mock-hospital", "data": {"age": 45, "gender": "female", "diagnosis": "Flu"}}
```

These need full access:

| Endpoint | Body | Does |
|---|---|---|
| `POST /api/datasets/{dataset}/records/` | `{"data": {...}}` | Creates a record |
| `GET /api/datasets/{dataset}/records/{id}/` | | Returns one record |
| `PUT /api/datasets/{dataset}/records/{id}/` | `{"data": {...}}` | Replaces a record's data |
| `PATCH /api/datasets/{dataset}/records/{id}/` | `{"data": {...}}` | Changes the fields given |
| `DELETE /api/datasets/{dataset}/records/{id}/` | | Deletes a record |

Writes are validated against the dataset's fields. Errors name each field:

```json
{"data": {"age": "Invalid integer: must be a whole number.", "colour": "Unknown field."}}
```

## Filters

Each field gives query parameters by type:

| Type | Parameters |
|---|---|
| `integer`, `number`, `date` | `age=30`, `age__gte=30`, `age__lte=60` |
| `string` | `diagnosis=flu` (any case), `diagnosis__icontains=flu` |
| `choice` | `gender=female` |

Filters combine with AND. An unknown parameter or a value of the wrong type
returns 400, naming the parameter, rather than being ignored:

```json
{"name": "Unknown filter."}
```

## Aggregates

`GET /api/datasets/{dataset}/aggregate/` takes the same filters, plus:

| Parameter | Meaning |
|---|---|
| `group_by` | A field to group by. Not a `number` field |
| `avg`, `min`, `max` | Comma-separated numeric fields to compute |

`GET /api/datasets/patients/aggregate/?gender=female&group_by=diagnosis&avg=age`:

```json
{
  "count": 120,
  "avg": {"age": 47.2},
  "groups": [{"value": "Flu", "count": 64, "avg": {"age": 51.0}}],
  "suppressed_groups": 3
}
```

For anonymized access, groups smaller than the dataset's `min_group_size` are
left out and counted in `suppressed_groups`. If the whole result is smaller,
the response is `{"count": null, "suppressed": true}`.

## Sources

These need an admin role.

`GET /api/datasets/{dataset}/sources/` lists the dataset's sources and each
one's last sync.

`POST /api/datasets/{dataset}/sources/{source}/sync/` syncs one source now. It
returns the sync's result, with status 200 if it succeeded and 502 if the
source failed:

```json
{"status": "succeeded", "fetched": 3, "created": 2, "updated": 0, "rejected": 1, "error": "",
 "started_at": "2026-12-09T07:21:28Z", "finished_at": "2026-12-09T07:21:28Z"}
```

## Errors and limits

| Status | Means |
|---|---|
| 400 | A bad filter, field or body. The response names what was wrong |
| 401 | No token, or an expired one. Refresh it or log in again |
| 403 | Your role cannot do this, such as an anonymized role writing a record |
| 404 | No such dataset, record or source, or one you have no access to |
| 429 | Too many requests. Wait for the time in the `Retry-After` header |
| 502 | A source failed during a sync |

Each client may send 60 requests a minute without a token, and each user 600
with one. Signup, login, refresh and logout allow 10 a minute.
