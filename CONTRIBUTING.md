# Contributing

Bug reports, ideas and pull requests are welcome. For a large change, open an
issue first, so we can agree on the approach before you write the code.

## Set up

Follow [Try it locally](README.md#try-it-locally) in the README. You need uv
and Docker, and the tests need the local PostgreSQL from
`docker compose up -d db`.

## Make a change

1. Branch from `main`.
2. Make the change, with tests. Update the docs in `docs/` if behaviour changes.
3. Run every check CI runs:

   ```bash
   uv run tox
   ```

4. Open a pull request. CI must pass before it can merge, and `main` only
   takes squash or rebase merges, so history stays linear.

## Commit messages

Commits follow [Conventional Commits](https://www.conventionalcommits.org/).
The type decides the next version number, and the release notes are built from
the messages.

| Type | Use it for | Version bump |
|---|---|---|
| `feat` | A new capability | minor |
| `fix` | A bug fix | patch |
| `docs` | Documentation only | none |
| `refactor` | A code change that changes no behaviour | none |
| `build` | The image, packaging or dependencies | none |
| `ci` | Workflows | none |
| `chore` | Anything else, such as a release commit | none |

Write the subject in the imperative, under 72 characters: `fix: reject empty
source URLs`. Use the body to say why.

## Releases

Maintainers release from version tags. [docs/releasing.md](docs/releasing.md)
describes the process.
