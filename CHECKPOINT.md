# Recovery checkpoint

Status: implementation and release acceptance verified locally.

Recovery entry point: run `make test` and `make reproduce` from an installed environment, or follow the clean setup in README.md. Publication requires separate approval.

| Milestone | State | Evidence / command | Next action |
|---|---|---|---|
| Fixture and baseline | Verified | Fixed smoke expectations and independent Python oracle | Preserve as regression fixture |
| Core integration | Verified | CLI ingest, immutable raw bytes, dbt marts and atomic publication | Full-refresh historical rows if model rules change |
| Evaluation and failure tests | Verified | 9 pytest cases, 12 dbt checks per successful build, three paired trials | Repeat using the committed lock |
| Clean reproduction and demo | Verified | Fresh macOS arm64 environment, clean repeat, loopback API and three screenshots | Follow README demo walkthrough |
| Documentation and claim audit | Verified | Checked relative links, source hash, screenshot hashes and evidence totals | Local handoff |

## 2026-12-01 · Fixture and baseline verified

- Added `lakehouse/fixture.py`, `lakehouse/serialization.py`, `lakehouse/oracle.py` and `tests/test_fixture.py`.
- Ran `python3.11 -c 'import runpy; runpy.run_path("tests/test_fixture.py")["test_smoke_oracle"]()'`. The independent integer-cents oracle passed the fixed sale, partial refund, late customer change and replay assertions.
- Initial dependency install failed on sandbox DNS. Retried with network authorization into the project-local virtual environment.
- Next: lock resolved dependencies and exercise the tiny fixture through the warehouse CLI.

## 2026-12-01 · Warehouse and correction verified

- Resolved and pinned Python dependencies in `requirements.lock`. `.venv/bin/python -m pip check` passed.
- Built the smoke fixture through `python -m lakehouse fixture` and `python -m lakehouse build`. Added typed raw tables, dbt staging, dimension, facts, KPI, and atomic publication.
- `make test` passed 9 tests. The suite exercised exact oracle equality, full refresh, replay, dimension-only correction, stale versions, malformed inputs, identity/version conflicts and rollback for excessive or orphan returns. The dbt build ran 12 warehouse checks.
- `make demo` passed. Jan 10 moved 8,500 → 8,200 cents and Jan 15 moved −1,800 → −1,700 cents. Replay added no batches.
- First `make reproduce` failed because BSD time was denied access to `sysctl kern.clockrate`. Replaced it with Python's process resource accounting. Added dashboard, trace API and benchmark harness.
- Next: verify the dashboard through its HTTP entry point, run the clean-copy acceptance suite, and record performance and screenshots.

## 2026-12-01 · Clean acceptance and handoff verified

- Installed from `requirements.lock` with `make setup` in a temporary copy without an environment or generated data. Tested on Python 3.11.15, macOS 26.4.1 (25E253), arm64. The sandbox also blocked the hardware-brand sysctl, so the manifest records the processor architecture via Python.
- Ran `make test` (9 passed), `make demo`, `make reproduce`, the documented small reproduction command and the manual fixture/build/replay/snapshot/full-refresh sequence. The manual snapshots were byte-identical. The 12 dbt warehouse checks passed on successful builds.
- Ran both loopback dashboards via `make serve`. Verified daily JSON, initial and corrected sale lineage, corrected return lineage and its raw batch SHA-256, HTTP 400 and 404 responses. Captured and visually reviewed the three screenshots in `docs/screenshots/`.
- All 14,250 default final mart rows matched the Python oracle and full refresh. Independent clean repeats and replay matched. Across three paired trials the median was 2.1455 s incremental and 2.1369 s full refresh. The 298,876,928-byte build RSS bound and 12,011,880-byte pre-publication warehouse sample were within the default design budgets.
- Added README, architecture diagrams, input contract, evaluation report, interview guide and evidence-backed resume bullets. Verified the manifest source fingerprint, screenshot checksums and document links. Evidence is in `docs/run-manifest.json` and `docs/demo-evidence.json`.
- Initialized a project-local Git repository on `codex/lakehouse360`. Next safe action is local review. Repository publication awaits explicit approval.

## 2026-12-01 · Public release audit

- Reviewed the publication tree and all three PNGs. Confirmed screenshots show only synthetic dashboard data and have no ancillary PNG metadata. Checked tracked text and Git metadata for secrets, personal contact details and local paths.
- Converted the technical material to `DESIGN_DECISIONS.md` and updated README links. The personal notes are ignored locally and absent from the release history. Rewrote the unpublished root commit with GitHub noreply author and committer identity.
- Matched all 58 installed dependency versions against the lock and inspected their license metadata. Dependencies install separately. Code, docs, synthetic fixtures and project-generated screenshots contain no bundled third-party material. The README records the project's default copyright status.
- Re-ran `make test`, `make demo` and `make reproduce WORK=.work/publication-audit`. The new evaluation matched the recorded source fingerprint, source hashes and exact oracle rows. The original timings remain in the recorded manifest.
- Next release step: push the audited commit to the public repository's default branch and verify the remote ref, repository visibility and topics.
