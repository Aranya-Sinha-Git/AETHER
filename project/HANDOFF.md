# Current handover

**2026-12-30 - T15 active, configuration frozen.** Gate 3 passed at T14 code commit `ba559c8`. The existing Cedar holdout was opened before a manifest and is excluded from confirmatory claims. Frozen configuration: `project/t15-run-manifest.json`, covering Qwen2.5-1.5B CPU identity/settings, unchanged T08 thresholds, retrieval/verifier revisions, compression, six configurations, five workloads, seeds and metrics. The Qwen, MiniLM and DeBERTa artifacts are present locally.

Next: obtain a fresh dataset from a separate evaluator without reading its labels; record its SHA-256 and frozen-manifest SHA in `project/t15-data-lock.json`, commit that lock, then inspect and run the dataset. Do not tune thresholds. Keep the synthetic-data limitation explicit and do not begin T16 until T15 checks and evidence pass.
