# Releasing

A release publishes the same version in three places: the Python package on
PyPI, the container image on Docker Hub, and a GitHub Release with notes. A
version tag starts it, and `.github/workflows/release.yml` does the rest.

## Cut a release

Versions follow [semantic versioning](https://semver.org/). Pick the next one
from the commits since the last release: `fix:` commits bump the patch number,
`feat:` the minor, and breaking changes the major. Below 1.0, breaking changes
bump the minor.

1. Set `version` in `pyproject.toml`, refresh the lockfile, and open a pull
   request. `main` takes changes only through pull requests that pass CI.

   ```bash
   git switch -c release/0.2.0
   uv lock
   git commit -am "chore: release 0.2.0"
   git push -u origin release/0.2.0
   gh pr create --fill
   ```

2. After the pull request merges, tag the merged commit on `main` and push the
   tag:

   ```bash
   git switch main && git pull
   git tag -a v0.2.0 -m "v0.2.0"
   git push origin v0.2.0
   ```

3. Watch the run under the repo's Actions tab. If the `release` environment
   requires approval, approve it there.

The workflow then:

| Step | What happens |
|---|---|
| Version check | Fails if the tag doesn't match `version` in `pyproject.toml` |
| Checks | Runs the same format, lint, type and test checks as CI |
| Build | Builds the wheel and sdist, installs the wheel in a clean environment and runs it |
| Scan | Builds the image and fails on any critical or high vulnerability that has a fix |
| PyPI | Publishes the wheel and sdist as `federated-data-gateway` |
| Docker Hub | Builds for amd64 and arm64, and pushes `abin002/federated-data-gateway` tagged `0.2.0`, `0.2` and `latest`, with an SBOM and build provenance |
| Sign | Signs the image with cosign, using the workflow's GitHub identity |
| GitHub Release | Creates the release, attaches the wheel and sdist, and writes notes from the commits since the last tag |

Nothing is published unless every check, the build and the scan pass. If one
of those fails, fix the cause, then delete the tag and push it again.

If a publish step fails after the other succeeded, rerun the failed jobs from
the run's page instead. Don't push the tag again: PyPI never accepts the same
version twice.

To try the pipeline without publishing, run the Release workflow by hand from
the Actions tab. It runs the checks, the build and the scan, and skips every
publish step.

## Verify a published image

Anyone can check that an image was built by this repo's release workflow:

```bash
cosign verify docker.io/abin002/federated-data-gateway:0.2.0 \
  --certificate-identity-regexp '^https://github.com/abin-m/federated-data-gateway/\.github/workflows/release\.yml@refs/tags/v' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

## One-time setup

The workflow stores no PyPI token. PyPI trusts the workflow's GitHub identity
instead, through trusted publishing. Docker Hub needs an access token.

**PyPI.** Sign in to pypi.org, open *Your projects*, then *Publishing*, and add
a pending publisher for GitHub with:

| Field | Value |
|---|---|
| PyPI project name | `federated-data-gateway` |
| Owner | `abin-m` |
| Repository name | `federated-data-gateway` |
| Workflow name | `release.yml` |
| Environment name | `release` |

The first release creates the project on PyPI.

**Docker Hub.** On hub.docker.com, create the repository
`abin002/federated-data-gateway`, then open *Account settings*, then *Personal
access tokens*, and create a token with *Read & Write* access.

**The `release` environment.** The publish jobs run in a GitHub environment
called `release`, which holds the Docker Hub credentials. Environment secrets
are readable only by jobs in that environment, unlike repository secrets, which
every workflow can read. In the GitHub repo, open *Settings*, then
*Environments*, then `release`, and set:

| Setting | Value |
|---|---|
| Deployment branches and tags | Selected branches and tags, with the tag rule `v*` |
| Environment secret `DOCKERHUB_USERNAME` | `abin002` |
| Environment secret `DOCKERHUB_TOKEN` | the token |
| Required reviewers (optional) | yourself, so each release waits for your approval |

**Tag protection.** A ruleset on `v*` tags lets only admins create, move or
delete them, so nobody else can start a release. Admins can still delete a tag
whose release failed before publishing.
