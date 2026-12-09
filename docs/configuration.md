# Configuration

The gateway reads one YAML file, named by the `GATEWAY_CONFIG_PATH` environment
variable. It defines who can do what, which datasets exist, and where their
records come from. Environment variables hold everything secret or specific to
one deployment. [operations.md](operations.md#settings) lists them.

Check a config before you deploy it:

```bash
GATEWAY_CONFIG_PATH=my-config.yaml DJANGO_DEBUG=true uv run python manage.py check
```

## A complete example

This config serves one dataset of patient records, synced from one hospital.

```yaml
roles: [admin, doctor, researcher]
admin_roles: [admin]
signup_roles: [researcher]

datasets:
  patients:
    title: Patient records
    record_id_field: patient_id
    identifiable_roles: [doctor]
    anonymized_roles: [researcher]
    min_group_size: 5
    fields:
      patient_id: {type: string, identifying: true}
      name: {type: string, identifying: true}
      age: {type: integer}
      gender: {type: choice, choices: [male, female, other]}
      diagnosis: {type: string}
      admitted_on: {type: date, required: false}
    sources:
      city-hospital:
        name: City Hospital
        url: https://city-hospital.example/api/patients
        records_path: data.items
        headers_from_env:
          Authorization: CITY_HOSPITAL_TOKEN
        field_map:
          patient_id: id
          name: patient.full_name
          age: patient.age
          gender: patient.sex
          diagnosis: condition
          admitted_on: admission.date
```

[federated_gateway/examples/](../federated_gateway/examples/) has this healthcare config and an air-quality config
that shares no field with it.

## Roles

| Key | Default | Meaning |
|---|---|---|
| `roles` | required | Every role a user can have |
| `admin_roles` | `[admin]` | Roles with full access to every dataset, who can also sync sources |
| `signup_roles` | `[]` | Roles anyone can pick at signup. Empty turns signup off |

Give the other roles in the Django admin at `/admin/`. A Django superuser
counts as an admin whatever their role.

## Datasets

Each key under `datasets` is the dataset's slug, used in URLs. Slugs are
lowercase letters, digits and hyphens.

| Key | Default | Meaning |
|---|---|---|
| `title` | required | A name for people |
| `description` | `""` | One or two sentences about the data |
| `record_id_field` | required | The field that identifies a record within a source. It must be required |
| `fields` | required | The dataset's fields, described below |
| `identifiable_roles` | `[]` | Roles that see whole records and can write them |
| `anonymized_roles` | `[]` | Roles that see records without identifying fields |
| `min_group_size` | `5` | The smallest group an anonymized role sees in an aggregate |
| `sources` | `{}` | Where records come from, described below |

A role in neither list cannot see the dataset at all.

## Fields

Each key under `fields` is a field name: lowercase letters, digits and
underscores, starting with a letter.

| Key | Default | Meaning |
|---|---|---|
| `type` | required | `integer`, `number`, `string`, `date` or `choice` |
| `choices` | none | The allowed values. Required for `choice`, and only allowed there |
| `required` | `true` | Whether every record must have a value |
| `identifying` | `false` | Hide the field from anonymized roles, and refuse it as their filter |
| `description` | `""` | What the field holds, shown in the dataset's API description |

The gateway converts values from sources to the field's type, and rejects the
record if a value doesn't fit:

| Type | Accepts | Stored as |
|---|---|---|
| `integer` | `45`, `"45"`, `45.0` | `45` |
| `number` | `2.5`, `"2.5"` | `2.5` |
| `string` | any single value, trimmed, not empty | `"Flu"` |
| `date` | `"2024-03-01"`, `"2024-03-01T09:30:00"` | `"2024-03-01"` |
| `choice` | one of `choices`, exactly | `"female"` |

Lists, objects and booleans are rejected for every type. An empty value counts
as missing.

Mark a field `identifying` if it could point at a person or a private thing on
its own: names, IDs, addresses, phone numbers. Fields that identify only in
combination, such as age and postcode, are what `min_group_size` protects.

## Sources

Each key under a dataset's `sources` is the source's slug.

| Key | Default | Meaning |
|---|---|---|
| `name` | required | A name for people |
| `url` | required | The URL to `GET`. Must be `https` unless `SOURCE_URL_REQUIRE_HTTPS=false` |
| `records_path` | `""` | Dotted path to the list of records in the response. Empty means the response is the list |
| `field_map` | required | Dataset field to dotted path in one source record. Must include `record_id_field` |
| `headers_from_env` | `{}` | Header name to the environment variable that holds its value |
| `timeout_seconds` | `5` | How long to wait for the source, up to 60 |

Given this response:

```json
{"data": {"items": [{"id": "P1", "patient": {"full_name": "Alice Example", "age": "45"}}]}}
```

`records_path: data.items` finds the list, and `name: patient.full_name` maps
`"Alice Example"` into the record's `name` field. A path that doesn't exist
gives a missing value.

Keep credentials out of the config. `headers_from_env` names a variable, and
the sync fails with a clear error if that variable isn't set.
