# Current handover

**2026-12-31 — T17 verified; T18 publication readiness blocked after Gate 4 conditional pass.** T15 remains frozen: 1,620 observations, 6 configurations, 5 workloads, 0 HTTP errors, 0 approved semantic hits, 71.9–76.1% prompt-token reduction, lower accuracy on 2 workloads, and 2,238.3 MiB peak working set in a separate repeat. Do not tune against the blind dataset.

T16–T18 CI passed. Independent Gate 4 conditional pass: evidence matched, clean wheel demo passed 7/7. See docs/FINAL-AUDIT.md.

**Website** — Run `python website/build.py` with T17 archives in dist/. Open dist/site/index.html. How it works explains eight recorded T10 requests. The separate demo replays T15. Both work offline. Keep archives local.

**Resume** — Obtain owner license choice, review dependency notices, rebuild archives and site, then repeat final review. No public deployment or release.
