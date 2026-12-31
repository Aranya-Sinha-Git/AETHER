# Current handover

**2026-12-31 — T17 verified; T18 publication readiness blocked after Gate 4 conditional pass.** T15 remains frozen: 1,620 observations, 6 configurations, 5 workloads, 0 HTTP errors, 0 approved semantic hits, 71.9–76.1% prompt-token reduction, lower accuracy on 2 workloads, and 2,238.3 MiB peak working set in a separate repeat. Do not tune against the blind dataset.

T16–T18 CI passed. Independent Gate 4 conditional pass: evidence matched, clean wheel demo passed 7/7. See docs/FINAL-AUDIT.md.

**T16 homepage follow-up** — The local build includes the recorded request preview, scroll-driven walkthrough, prompt inspector and T15 workload explorer. The UI review fixes cover sticky-header focus, mobile chart navigation, synchronized walkthrough chapters and independently labeled recordings. Windows build, JavaScript syntax, offline browser, axe and 14-file ZIP checks passed. CPU suite passed 117 with 8 optional skips. See project/STATUS.md for check coverage. Rebuild locally with `python website/build.py` using the T17 archives in dist/.

**Website** — https://aether-1000.netlify.app/ serves owner-authorized Netlify deploy `6b35f784f5bb5d7651500e4d`, which predates the homepage refresh. The one-off deployment contains the wheel and source archives. The installation guide has Windows PowerShell and macOS/Linux instructions. The macOS/Linux commands remain unrun on those systems.

**Resume** — Obtain owner license choice, review dependency notices, rebuild archives and site, then repeat final review. The website is public; no package registry release has occurred.
