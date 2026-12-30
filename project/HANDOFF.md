# Current handover

**2026-12-30 - T15 locally complete; CI pending.** Gate 3 passed at T14. T15 used manifest v2 and a fresh independently authored synthetic dataset, both hash-locked before runner inspection. The original Cedar holdout remains excluded and T08 thresholds were unchanged.

Primary run: 1,620 observations across six configurations and five workloads, three measured repeats, zero HTTP errors. The separate memory repeat matched all answer, cache, call, token and correctness fields and measured 2,238.3 MiB peak working set; do not pool its observations. T15 focused tests passed 9/9, CPU suite 116 passed / 8 optional skips, and `pip check` is clean. See `docs/T15-EVALUATION.md` and `project/t15-evaluation-evidence.json`.

Negative findings: no verified semantic hits across 15 paraphrase opportunities; compression saved 71.9–76.1% prompt tokens but lowered family-level exact match on two workloads; the model failed near-miss polarity and some exception quantities. Do not tune on this blind set.

**Resume:** inspect the T15 staged diff, commit and push only runner/tests/evidence/report/project records, verify Windows CI and remote SHA, then start T16 static replay. T16 should label replay data and make the T15 failures visible. Do not deploy or publish artifacts.
