# Current handover

**2026-12-30 - T15 evidence complete; portability fix awaiting CI.** T15 used the manifest v2 and independently authored synthetic dataset locked before runner inspection. The original Cedar holdout stays excluded and T08 thresholds were unchanged.

Primary run: 1,620 observations across six configurations and five workloads, three measured repeats, zero HTTP errors. The separate memory repeat matched all answer/cache/call/token fields and measured 2,238.3 MiB peak working set; its rows were not pooled. Findings and reproducibility commands are in `docs/T15-EVALUATION.md` and both T15 evidence files. Negative results: zero approved semantic hits; compression saved tokens but lowered exact match on two workloads; near-miss polarity and exception quantity errors remain.

Windows CI run 52820877798 failed because Git checkout LF/CRLF conversion changed a frozen JSON hash. The runner now accepts only raw, LF or CRLF-equivalent hashes, and a CRLF regression passes locally. Focused tests pass 10/10, CPU suite 117 passed / 8 optional skips, and `pip check` is clean.

**Resume:** stage the line-ending portability fix and updated records, commit/push, verify Windows CI and remote SHA, then start T16 static replay. Label every panel as replay data and show the T15 failures. Do not deploy or publish.
