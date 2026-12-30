# Current handover

**2026-12-30 - T15 active, data locked.** Gate 3 passed at T14 code commit `ba559c8`. The existing Cedar holdout is excluded from confirmatory claims. Manifest v2 fixes Qwen2.5-1.5B CPU identity/settings, unchanged T08 thresholds, retrieval/verifier revisions, compression, six configurations, five workloads, seeds and scoring. The first dataset draft was rejected for three value overlaps. A new separate-evaluator dataset and manifest hash are locked in `project/t15-data-lock.json`; evaluator checks passed, but the runner must independently validate before use.

Next: request another fresh dataset authored after manifest v2; record its SHA-256 and manifest SHA in `project/t15-data-lock.json`, commit the lock, then inspect and run it. Do not tune thresholds. Keep the synthetic-data limitation explicit and do not begin T16 until T15 checks and evidence pass.
