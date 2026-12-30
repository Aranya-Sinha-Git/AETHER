# Current handover

**2026-12-31 — T16 local replay complete; commit and CI pending.** T15 remains frozen and unmodified. Its matched run had 1,620 observations, six configurations, five workloads, zero HTTP errors and zero approved semantic hits. Compression reduced prompt tokens 71.9–76.1% and lowered exact-match family accuracy on two workloads. The separate repeat measured 2,238.3 MiB peak working set. Do not tune on this dataset. `docs/T15-EVALUATION.md` now uses Git LF blob digests and separately lists Windows CRLF hashes.

T16 is an offline static file replay with four scenarios, five events and all 30 event/configuration combinations. Desktop `file://`, keyboard selection/toggle, baseline versus compressed context, and the narrow CSS breakpoint at 140% browser zoom were checked. The page shows misses and quality failures, labels all data as saved synthetic replay, and has no remote asset references. `node --check` and data-matrix checks pass.

T17 work is present but must stay out of the T16 commit: uncommitted edits are in `pyproject.toml`, `src/aether/cli.py`, `README.md` and `docs/DEVELOPMENT.md`.

**Resume:** stage only `demo/` and project records, commit/push T16, then verify CI and remote SHA. After that, finish the clean wheel/sdist install and fixture walkthrough for T17. Stop at T18 for its independent review. No public deployment has occurred.
