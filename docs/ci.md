# CI and releases

## Summary
- Status: enabled in Woodpecker (Woodpecker repository id 11). `checks` passed on `main` (manual pipeline 1, 13 Dec 2026). Not yet: the release token and its agent, and `checks` as a required status.
- CI runs on the homelab Woodpecker (k3s), not GitHub-hosted runners: Mike's exception for this SpecterRealm org repository (GitHub minutes).
- Releases go to this repository's GitHub Releases: Mike's exception to "no more GitHub services", for this repository only.
- No Node build step, ever (CP-641).

## Pipelines

| File | Runs on | What it does |
| --- | --- | --- |
| `.woodpecker/checks.yaml` | every pull request, push to `main`, manual | `scripts/lint.sh` then `scripts/test.sh`. Status `ci/woodpecker/pr/checks`, the required check. Default agent, no secrets. |
| `.woodpecker/release.yaml` | tag `v<semver>` on `main` HEAD; manual dry run on `main` (`JOB=release DRY_RUN=true VERSION=<semver>`) | checks, then `scripts/build_release.py` (source tarball + `SHA256SUMS` in `dist/`), then `scripts/publish_release.py` creates or updates the GitHub Release. A tag with a suffix (`v0.2.0-rc.1`) is a pre-release. |
| `.woodpecker/capture.yaml` | not written yet | The ticket-driven Docker capture job (CP-641). Its own file, started by hand, so the checks pipeline stays the required check. |

Run the checks locally the same way CI does:

```sh
bash scripts/lint.sh
bash scripts/test.sh
# exactly as CI: docker run --rm -v "$PWD":/src:ro -w /src python:3.13-slim bash -c 'bash scripts/lint.sh && bash scripts/test.sh'
```

`scripts/test.sh` runs every folder that holds `tests/test_*.py`, so a new module's tests run in CI without a pipeline change. Tests that need a cp-verdant checkout skip unless `CP_VERDANT_ROOT` is set.

Neither script looks at files that git ignores, such as `workspace/`. The image has no git, so `scripts/list_files.py` reads the `.gitignore` files there.

Lint is stdlib only (the image installs nothing): every Python file compiles, every `*.sh` parses with `bash -n`, and the Woodpecker files escape shell dollar signs (`scripts/lint_woodpecker.py`; Woodpecker substitutes `$name` and `${...}` everywhere in the file, comments included, LAB-1749). A single `$` is allowed only before `CI_*` variables.

## Releasing

1. Merge to `main`; wait for checks to pass.
2. Optional dry run: Woodpecker, this repository, **Manually run pipeline**, branch `main`, variables `JOB=release`, `DRY_RUN=true`, `VERSION=0.1.0`.
3. `git tag v0.1.0 && git push origin v0.1.0` from `main` HEAD. A tag not on `main` HEAD fails at `prepare`.

## Enabling this repository (one-time, hand steps)

This is the first SpecterRealm org repository on Woodpecker. Every repository enabled so far (homelab-infra, nexus, platform-bootstrap, my-workbench, skills, MichaelHeaton, minecraft-modpack-cp-verdant) is under the MichaelHeaton account, enabled per homelab-infra `docs/runbooks/woodpecker-enable-repo.md`. That runbook applies, plus the org-specific steps marked **org**.

1. **org** Grant the Woodpecker OAuth app access to the SpecterRealm organisation: GitHub, SpecterRealm, Settings, Third-party access (OAuth app policy), approve the Woodpecker app. Woodpecker signs in with an OAuth app, not a GitHub App (homelab-infra `docs/woodpecker.md`), so it sees org repositories only after this. Then in Woodpecker, sign out and in again so it re-syncs the repository list.
2. Woodpecker (LAN or VPN), **Repositories**, **Add repository**, `SpecterRealm/minecraft-packforge`, **Enable**. Check: the repository's Settings, Webhooks, shows `https://hooks.specterrealm.com/ci/api/hook?...` with a green first delivery.
3. **org** homelab-infra PR: add the repository to `config/woodpecker-repos.yaml` with `visibility: public` and `require_approval: forks` (public repository; a fork's pull request must wait for approval). The file's `name` is documented as "repository name under MichaelHeaton", so the loader needs an owner field (or the full `SpecterRealm/minecraft-packforge` name) first. Then run Ops Runbook `woodpecker-repo-settings-apply` with `repo=minecraft-packforge` and check `woodpecker-repo-settings-check` passes.
4. **org** On GitHub, the organisation's Actions setting "Require approval for all external contributors" stays on (the public-repository guard).
5. Open a pull request. Check: `ci/woodpecker/pr/checks` appears and passes; Loki has `{woodpecker_repo="minecraft-packforge"}`.
6. platform-bootstrap PR: list `ci/woodpecker/pr/checks` as the required status check on `main` (after a few green runs).

## Release token (homelab-infra, before the first tag)

The release pipeline routes to a dedicated agent (`labels: network: packforge-release`) and mounts the k8s Secret `pipeline-minecraft-packforge`, key `github_release_token`. Per homelab-infra `docs/woodpecker.md` ("Pipeline secrets"), a pipeline secret never sits in `woodpecker-steps`; it needs, as the CurseForge agent does:

- a fine-grained GitHub token, resource owner SpecterRealm, repository `minecraft-packforge` only, permission Contents: read and write; written to Vault `homelab/woodpecker/pipeline-minecraft-packforge` (`github_release_token=-`, pasted, so it stays out of shell history);
- an ExternalSecret over that path in the agent's step namespace;
- an agent with `WOODPECKER_AGENT_LABELS` `!network=packforge-release` and step labels refused, and an admission policy that starts only this repository's `tag` events and `manual` runs on `main`. (Or extend an existing secrets agent, if Mike prefers one agent for both.)

Until that lands, a tag or dry-run pipeline waits in pending: no agent takes it.
