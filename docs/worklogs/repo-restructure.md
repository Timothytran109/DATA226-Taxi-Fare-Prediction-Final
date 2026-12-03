# Repository restructure: requirements and Compose files into folders

## Identity and starting state

- Task: `repo-restructure` (no issue number). Date: 2026-12-03. Owner: Tim, with Claude assisting.
- Purpose: reduce clutter on the repository front page (22 tracked root files) and give assistants and teammates one map of where everything lives.
- Branch `claude/confident-meitner-3a8s6x`, fast-forwarded to `origin/main` before any edit. Clean working tree at start.
- Scope: file moves, reference updates and documentation only. No Python logic, model, data, artifact, API or dashboard behavior changed.

## Plan and acceptance criteria

1. Add `docs/REPO_MAP.md` (layout, what stays at the root and why, final versus earlier-pilot code, old-to-new path table) and link it from README and AGENTS.md.
2. Move the lock files to `requirements/` (`requirements.lock` becomes `pipeline.lock`, `build-requirements.lock` becomes `build.lock`, the rest drop the `requirements.` prefix) and the notebook and replay Compose files to `docker/`. `compose.yaml` and `pyproject.toml` stay at the root.
3. Update every live reference; leave historical worklogs and handoffs unchanged and point to the old-to-new table.
4. Acceptance: no old path in live files; Compose files resolve to the same configuration as before apart from the moved paths; every lock file still parses under `--require-hashes`; links resolve; the unit suite passes.

## Milestones and changes

- Moved with `git mv` (history preserved): 7 lock files, 4 `.in` files, 2 Compose files.
- Updated references in `.dockerignore`, `.github/workflows/tests.yml`, `docker/Dockerfile.pipeline`, `docker/Dockerfile.notebook`, both moved Compose files, the notebook cell and `notebooks/README.md`, `.in` and lock-file header comments, three `src/` docstrings/messages, README, RUNBOOK, START_HERE and FINAL_RESULTS.
- `docker/Dockerfile.pipeline` now copies the two lock files into `./requirements/` inside the build stage, so the `pip install -r requirements/...` paths read the same as in the repository. `.dockerignore` gained the `!requirements/` / `requirements/**` allowlist pair, matching how `docker/`, `src/` and `configs/` are allowed.
- The moved Compose files use `../` for host paths (Compose resolves relative paths against the folder of the Compose file; build context is `..`). Container-side paths (`/app/...`, `/workspace/...`, `/tmp/requirements.notebook.lock`) are unchanged.
- `docker/compose.notebook.yaml` previously had no `name:`, so its project name came from the directory name. It now sets `name: data-226-final-project`, the same as `compose.yaml`. This is the one intentional behavior difference; the service uses no named volumes or networks that matter.
- No `.py` file other than three docstrings/an error-message string was edited, so hash-pinned and CRLF files (`batch.py`, `fare_baseline.py`, `fare_model.py`) were not touched.

## Verification evidence

| Check | Outcome |
|---|---|
| `docker compose config` for `compose.yaml`, before versus after | Identical |
| `docker compose -f docker/compose.replay.yaml config` versus the pre-move output | One line differs: the host path of the demand-model lock file (`requirements.demand-model.lock` to `requirements/demand-model.lock`), as intended |
| `docker compose -f docker/compose.notebook.yaml config` versus the pre-move output | Differs only in project name and default network name (see above); build context and all mount sources resolve to the same absolute paths |
| `pip install --dry-run --no-deps --require-hashes -r requirements/<x>.lock` for all 7 lock files | Exit 0 for each |
| Workflow `tests.yml` | Parses as valid YAML (6 steps). **Not run on GitHub after the move**: the first run on this branch is unchecked |
| Grep for old names outside `docs/worklogs/` and `docs/handoffs/` | None left except bare `compose.*.yaml` names in the README's `docker/` row |
| Markdown link check over README, AGENTS, notebooks README and `docs/*.md` | One broken link: `docs/FINAL_RESULTS.md` links `worklogs/submission-readiness-audit.md`, which is not in the repository. Present on `main` before this task; not changed here |
| Full unit suite, `TZ=America/Los_Angeles`, venv built from the lock files, `/app` linked to the checkout | Ran 84 tests, OK (105 s). An earlier run with the venv not on `PATH` showed 22 import errors; that was my shell setup, not the change |

**Not tested:** a real `docker build` or `docker compose run` (no Docker daemon in this environment, so the `.dockerignore` allowlist and the `COPY` layout in `Dockerfile.pipeline` and `Dockerfile.notebook` are unexercised); the Kafka replay; the notebook run; the GitHub Actions run on the moved paths.

## Decisions and assumptions

- No new project decision; this is housekeeping. Layout is described in [REPO_MAP](../REPO_MAP.md).
- Assumption: the `.dockerignore` pattern `!requirements/`, `requirements/**`, then the named files follows the allowlist style already used for `docker/`, `src/` and `configs/`, and therefore lets the lock files into the build context.
- Historical worklogs and handoffs keep the old paths on purpose (they record what was run at the time); [REPO_MAP](../REPO_MAP.md#moved-files-old-path--new-path) maps old to new.

## Blockers and unresolved questions

- Someone with Docker should run `docker compose build pipeline` and `docker compose -f docker/compose.notebook.yaml build` once to confirm the image builds with the new layout. If either fails, record the log here.
- Confirm the GitHub Actions run passes after the push.
- The `submission-readiness-audit.md` link in FINAL_RESULTS is dangling; owner Kaushik.

## Handoff and next steps

Complete for review, pending the two build checks above. Not done and not requested: removing the empty `.gitkeep` files, lint fixes, adding ruff to CI, and filling the empty `.env.example`.
