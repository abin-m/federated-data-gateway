# Architecture

The gateway has three jobs. It pulls records from sources, stores them in one
schema, and answers queries with the view each role is allowed. This page
shows how each job works and why it is built that way.

## Components

| Component | Code | What it does |
|---|---|---|
| Config | `federated_gateway/api/config.py` | Loads and validates the YAML file that defines roles, datasets and sources |
| Sync | `federated_gateway/api/ingest.py` | Fetches a source, maps and validates its records, and upserts them |
| Schema | `federated_gateway/api/schema.py` | Converts values to field types, builds filters, and shapes records per role |
| Access | `federated_gateway/api/access.py` | Decides whether a user has full, anonymized or no access to a dataset |
| Views | `federated_gateway/api/views/` | The REST endpoints: auth, datasets, aggregates, sources and health |
| Storage | PostgreSQL | Users, records as JSONB, and a log of every sync |

## Sync

A sync turns one source's JSON into validated records. An admin starts one
through the API, or a scheduled job runs `manage.py sync_sources` for every
source.

```mermaid
sequenceDiagram
    autonumber
    participant Job as Scheduler or admin
    participant GW as Gateway
    participant Src as Source API
    participant DB as PostgreSQL

    Job->>GW: sync patients/hospital-a
    GW->>DB: create SyncRun (running)
    GW->>Src: GET url, headers from env, no redirects
    Src-->>GW: JSON body
    GW->>GW: find the list at records_path
    loop each source record
        GW->>GW: map fields with field_map
        GW->>GW: validate and convert types
        alt valid
            GW->>DB: upsert Record by dataset, source and record ID
        else invalid
            GW->>GW: count as rejected
        end
    end
    GW->>DB: finish SyncRun with counts and status
    GW-->>Job: created, updated, rejected
```

A record that fails validation is counted and skipped, so one bad row never
blocks a source. A source that fails outright, by timing out, returning an
error or redirecting, marks the run as failed and changes no records.

## Query

Every request to a dataset first works out the caller's access, from their
role and the dataset's config. Access then decides what the query may filter
on and what the response contains.

```mermaid
sequenceDiagram
    autonumber
    actor R as Researcher
    participant GW as Gateway
    participant DB as PostgreSQL

    R->>GW: GET /api/datasets/patients/aggregate/?group_by=diagnosis
    GW->>GW: check the JWT and read the user's role
    GW->>GW: role is in anonymized_roles, so access is anonymized
    GW->>GW: refuse filters on identifying fields
    GW->>DB: count and group the matching records
    DB-->>GW: groups with counts
    GW->>GW: drop groups smaller than min_group_size
    GW-->>R: counts, and how many groups were dropped
```

| | Full access | Anonymized access |
|---|---|---|
| Record ID | The real one | An HMAC of dataset, source and record ID |
| Identifying fields | Shown, and can be filtered | Hidden, and refused as filters |
| Single records by ID | Yes | No |
| Writes | Yes | No |
| Aggregates | Every group | Groups of at least `min_group_size` |

A dataset the caller has no access to returns 404, the same as one that doesn't
exist, so its name doesn't leak.

## Data model

```mermaid
erDiagram
    USER {
        string email UK
        string role "a role from the config"
        string password "hashed"
    }
    RECORD {
        string dataset "slug from the config"
        string source "slug, empty if created through the API"
        string record_id "unique per dataset and source"
        jsonb data "validated against the dataset's fields"
        datetime created_at
        datetime updated_at
    }
    SYNC_RUN {
        string dataset
        string source
        string status "running, succeeded or failed"
        int fetched
        int created
        int updated
        int rejected
        string error
    }
```

Datasets and sources live in the config, not the database, so the tables
refer to them by slug. Adding a dataset needs no migration.

## Design decisions

**Store records, then query them.** The gateway copies records in on a
schedule instead of calling every source on each request. Queries stay fast and
available when a source is slow or down, and filters and aggregates run in the
database instead of in memory. The cost is freshness: data is as current as the
last sync.

**Config in a file, not the database.** Roles, datasets and sources are code
that should be reviewed, versioned and deployed like code. A file can live in
git, go through review, and be mounted from a Kubernetes ConfigMap.
`manage.py check` validates it, so a bad config fails the deploy instead of a
request.

**One JSONB table for every dataset.** Records of any shape share one table,
with a GIN index on the data. Exact-match filters run as JSON containment
queries (`data @> {...}`), which the index serves. A new dataset is a config
change, not a migration.

**Keyed pseudonyms.** A plain hash of a short patient ID can be reversed by
hashing every possible ID. The gateway uses an HMAC keyed with
`ANONYMIZATION_KEY`, so pseudonyms are stable but cannot be reversed without
the key.

**Small-group suppression.** Hiding names is not enough. A count of one person
aged 70 with a rare diagnosis identifies them. Aggregates for anonymized roles
drop any group below the dataset's `min_group_size`.

**Credentials stay in the environment.** A source's config names environment
variables for its headers, and never holds the values. Config files can then be
committed and shared.

**Outbound calls are narrow.** Syncs never follow redirects, and outside debug
mode they call only `https` URLs. Only an operator can add a source, through
the config. Together these keep a source from steering the gateway at internal
addresses.
