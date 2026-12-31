# Current handover

**2026-12-31 — T17 verified; T18 publication readiness blocked after Gate 4 conditional pass.** T15 remains frozen: 1,620 observations, 6 configurations, 5 workloads, 0 HTTP errors, 0 approved semantic hits, 71.9–76.1% prompt-token reduction, lower accuracy on 2 workloads, and 2,238.3 MiB peak working set in a separate repeat. Do not tune against the blind dataset.

T16–T18 CI passed. Independent Gate 4 conditional pass: evidence matched, clean wheel demo passed 7/7. See docs/FINAL-AUDIT.md.

**T16 page split** — The homepage now covers the product and installation. The Cedar rules, interactive demos, walkthrough and results are on `demo.html`. Five legacy homepage bookmarks still reach their sections. The offline browser, axe and 15-file ZIP checks passed. CPU suite passed 117 with 8 optional skips. See project/STATUS.md for coverage. Rebuild with `python website/build.py` using the T17 archives in dist/.

**Website** — https://aether-1000.netlify.app/ serves production deploy `6b3608a50c2ebf9be74c54bd` from `4ff126c`. The dedicated demo is at https://aether-1000.netlify.app/demo. Live checks passed for the homepage, demo, detailed walkthrough, and legacy bookmarks. All 15 public paths returned HTTP 200 and both package checksums matched. The macOS/Linux installation commands remain unrun on those systems.

**Resume** — Obtain owner license choice, review dependency notices, rebuild archives and site, then repeat final review. The website is public; no package registry release has occurred.
