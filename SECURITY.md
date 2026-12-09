# Security policy

## Report a vulnerability

Report it privately through GitHub: open the repo's **Security** tab and choose
**Report a vulnerability**. Please don't open a public issue.

Include what an attacker could do, the version affected, and the steps to
reproduce it. You'll get a reply in the private advisory, where we can agree on
a fix and a disclosure date.

## Supported versions

Only the latest release gets security fixes. Fixes ship as a new patch release
on PyPI and Docker Hub.

## Verify what you run

Release images are signed. [docs/releasing.md](docs/releasing.md#verify-a-published-image)
shows how to check that an image was built by this repo's release workflow.
