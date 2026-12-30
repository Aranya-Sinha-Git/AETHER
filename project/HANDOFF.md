# Current handover

**2026-12-30 — T15 verified; T16 active.** T15 used manifest v2 and a fresh independent synthetic dataset locked before runner inspection. The earlier Cedar holdout remains excluded; T08 thresholds were unchanged.

The matched evaluation produced 1,620 observations across six configurations, five workloads and three repeats, with zero HTTP errors. A separate identical trace repeat measured 2,238.3 MiB peak working set and was not pooled. T15 found zero approved semantic hits; compression saved 71.9–76.1% of prompt tokens but lowered exact-match family accuracy on two workloads; near-miss polarity and exception quantity failures remain. Preserve these results without tuning on the blind set. Details and raw evidence: `docs/T15-EVALUATION.md` and `project/t15-*-evidence.json`.

Focused T15 tests: 10/10. CPU suite: 117 passed, 8 optional skips (125 total). `pip check` passed. Windows CI run 52822347180 passed `test`, `hnsw-optional` and `cluster-optional` on `1438f9a8002fc4155a6d503d5c2056ed3087301e`; `origin/main` matched. The earlier run 52820877798 failed due to LF/CRLF checkout conversion; lock validation now accepts line-ending-equivalent bytes only and has a CRLF regression.

**Resume:** complete T16 as a local static replay using only approved synthetic T15 examples. Clearly label replay data, include the measured failures and evidence links, verify desktop and narrow mobile layouts, then run the documented checks and update records. Do not deploy or publish. After T16, continue T17, then stop for the T18 independent audit.
