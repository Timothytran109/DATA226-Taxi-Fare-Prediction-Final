# Initial Docker pipeline environment

- Date: 2026-11-29; task `pipeline-environment`; no issue/PR supplied.
- Branch/commit: `main`, `c3e4b73522c4c45336e86c36c60008588991e35e`.
- Owner: Codex assisting Tim's environment/integration work.
- Starting tree: only the newly added Yellow Taxi dictionary PDF is untracked. Preserve it and unrelated local data. Task authorizes environment implementation and synthetic smoke checks, not ingestion or other services; no commit/push.

## Plan and acceptance

Read shared context; inspect layout/dictionary/dependencies; choose documented compatible pinned runtimes; implement installed package, local Spark container, limited mounts and synthetic checks; validate Docker where available, static checks otherwise; update shared evidence and handoff.

## Investigation

- Read AGENTS and required Project, Playbook, Architecture, Contracts, Status, Decisions and worklog guidance. Existing pyproject contains Ruff settings only; no package manager or lock established. Docker directories contain placeholders.
- Read the complete one-page `data_dictionary_trip_records_yellow.pdf` with installed pdftotext. It is dated March 18, 2025; describes source field meanings, not an observed schema or approved cleaning/prediction contract.
- Found nonempty misplaced `data/raw/year=2024/month=01/` with a Parquet-named file. Preserve it; do not move/delete or claim valid TLC data/coverage based on existence. Intended layout adds `yellow/`. No directory normalization is safe/needed for this nonempty tree.

## Changes, checks and decisions

### Implementation milestone

- Added `docker/Dockerfile.pipeline`, root `compose.yaml`, `.dockerignore`, `requirements.lock`, `build-requirements.lock`, packaging metadata/console command in `pyproject.toml`, and reusable `src/taxi_intelligence/smoke.py`. Preserved existing Ruff settings and empty `.env.example`; no established package manager was displaced.
- Single non-root container, installed non-editable package, local[2] default (configurable local[N]), two CPUs, no exposed services/socket/privileged mode, only relative data/artifact mounts. Build allowlist admits only Python source and required build metadata; no TLC downloads.
- Pin Python 3.12.10, Temurin JRE 17.0.15+6, PySpark 3.5.6 and Py4J 0.10.9.7. Official Spark 3.5.6 docs support Python 3.8+ and Java 17; release and compatibility links are in Runbook. Exact image index digests were queried from Docker Registry and package hashes from PyPI release JSON. Pip 25.1.1, setuptools 80.9.0 and wheel 0.45.1 are hash-locked separately so the PySpark source build uses known tools. OS apt repositories remain mutable; no bit-for-bit reproducibility claim.
- Updated README, Project, Architecture, Contracts, Decisions (D-008), Status, Runbook, data guidance and `configs/source-manifests/README.md`. Defined initial raw layout and versioned manifest location without choosing schemas/cleaning/targets. Dictionary field meanings are distinguished from observed schemas and acquisition metadata from authenticity guarantees. D-005/D-006 streaming/retraining commitments remain unchanged.

### Actual verification - 2026-11-29 (client local date)

- `docker version` initially failed: missing `//./pipe/dockerDesktopLinuxEngine` in context `desktop-linux`. The engine later became reachable on the actual build attempt without assistant installation/reconfiguration. Server version 29.9.3; no current Docker availability or mount-permission blocker remains.
- `docker compose config` and `docker compose config --quiet`: PASS. `docker compose build pipeline`: PASS, including digest-pinned bases, hash-checked dependency installation, project wheel installation/import, `pip check`, and `java -version`. Final allowlist/source build also passed after formatting/context refinement.
- `docker compose run --rm pipeline` twice: PASS, separate fresh containers; imported package 0.1.0 from `/usr/local/lib/python3.12/site-packages/`, Python 3.12.10, Java 17.0.15+6, Spark 3.5.6, local[2], expected transformed rows `[(2, 20), (3, 30)]`, Parquet overwrite/read, clean shutdown and exit 0. Writable dedicated data/artifact smoke directories verified as UID 10001. Native-Hadoop warning used builtin Java classes and did not fail these checks.
- `docker compose run --rm pipeline taxi-smoke --read-only`: PASS in a third fresh container, reading persisted Parquet without rewriting, clean shutdown, exit 0.
- Failure-path check via a subprocess calling `docker compose run --rm -e SPARK_MASTER=invalid pipeline`: PASS, expected exit 1 and actionable validation log. No synthetic or raw output was overwritten by this failure case.
- Actual BuildKit context audit using temporary `FROM scratch` / `COPY . /` and local output exporter: initially caught an unintended `docker/.gitkeep`. Tightened directory exclusions and repeated: PASS, exactly 19 allowlisted build/source files, no datasets/artifacts/credentials/Git/venv/reference PDFs. Temporary audit outputs are outside the repository. Rebuilt final pipeline successfully.
- Unmounted `docker run --rm --entrypoint python ...` image inspection: PASS, UID 10001, installed site-packages import, empty build workspace/data directory and no Git. An initial assertion that the build workspace directory itself must not exist failed; Docker recreates the WORKDIR for a subsequent build step. Inspection confirmed it is empty, so the corrected check asserts no retained source/build files rather than absence of an empty directory.
- Targeted Ruff check and format check: PASS (one initial import-order fix applied before final build/runs). TOML parsed and runtime dependency pin checked. `git diff --check`: PASS, with informational Windows line-ending normalization warnings only. No unrelated/full application tests run.
- Markdown validation: PASS, 23 nonempty UTF-8 documents, 176 relative links/anchors, balanced fences and final newlines. Updated the log after meaningful checks; rerun final checks before handoff.
- `git check-ignore -- data/raw/yellow/year=2024/month=01/example.parquet artifacts/_smoke/example .env .venv/example`: all four ignored. Manifest directory remains outside ignore rules. Raw file SHA-256 remains `c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510`, length 49,961,641 bytes. Raw bytes/layout left untouched; no ingestion or coverage verification performed.

## Handoff

Environment and synthetic verification complete. Next product task: one-month TLC ingestion, including validation/provenance, schema inspection, automatic target directory creation, versioned source manifest and collision-safe migration of the existing misplaced file after evidence review. This task did not download TLC data or implement ingestion, cleaning, CI, Kafka, training or serving.

Remaining choices: manifest format, source authenticity evidence, per-file schema/quality/coverage rules and migration execution. Linux-host UID/GID permissions beyond the tested Windows Docker mounts remain platform-specific verification. Use Runbook's exact PowerShell commands to repeat the build, two smoke runs and fresh-container read; the initial transient Docker issue is resolved in this session.

No commits or pushes. No raw files moved/deleted, no empty directories normalized, no Docker Desktop reconfiguration and no changes to shared accepted streaming/retraining behavior.
