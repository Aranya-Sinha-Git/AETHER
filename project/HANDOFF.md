# Current handover

**2026-12-31 — T17 verified; T18 publication readiness blocked after Gate 4 conditional pass.** T15 remains frozen: 1,620 observations, 6 configurations, 5 workloads, 0 HTTP errors, 0 approved semantic hits, 71.9–76.1% prompt-token reduction, lower accuracy on 2 workloads, and 2,238.3 MiB peak working set in a separate repeat. Do not tune against the blind dataset.

T16–T18 CI passed. Independent Gate 4 conditional pass: evidence matched, clean wheel demo passed 7/7. See docs/FINAL-AUDIT.md.

**T16 homepage follow-up** — The local build includes the recorded request preview, scroll-driven walkthrough, prompt inspector and T15 workload explorer. The UI review fixes cover sticky-header focus, mobile chart navigation, synchronized walkthrough chapters and independently labeled recordings. Windows build, JavaScript syntax, offline browser, axe and 14-file ZIP checks passed. CPU suite passed 117 with 8 optional skips. See project/STATUS.md for check coverage. Rebuild locally with `python website/build.py` using the T17 archives in dist/.

**Website** — https://aether-1000.netlify.app/ serves owner-authorized production deploy `6b360378e4402d5506c890ce` from `18ad2d3`. All four fixes passed live browser checks and all 14 public paths returned HTTP 200. The wheel and source archive matched the preceding deploy's download hashes. The macOS/Linux installation commands remain unrun on those systems.

**Resume** — Obtain owner license choice, review dependency notices, rebuild archives and site, then repeat final review. The website is public; no package registry release has occurred.
