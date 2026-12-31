# Current handover

**2026-12-31 — T17 verified; T18 publication readiness blocked after Gate 4 conditional pass.** T15 remains frozen: 1,620 observations, 6 configurations, 5 workloads, 0 HTTP errors, 0 approved semantic hits, 71.9–76.1% prompt-token reduction, lower accuracy on 2 workloads, and 2,238.3 MiB peak working set in a separate repeat. Do not tune against the blind dataset.

T16 `98dfc43` passed CI 52831433741. T17 `30df629` passed CI 52833622997; wheel/sdist, source parity 17/17, offline wheel demo 7/7, loopback service smoke, CPU 117 passed / 8 optional skips and `pip check` passed. T18 docs commit `7bc9eca` passed CI 52836213470; records commit `e2ca04b` passed CI 52836536223 and matched `origin/main`. T18 docs are in README, CONTRIBUTING, CHANGELOG, THIRD-PARTY-NOTICES and `docs/`; full details are in `docs/FINAL-AUDIT.md`.

Independent Gate 4 found no correctness mismatch: T15 claims matched evidence; installed wheel demo passed 7/7; isolated import, `pip check`, 62 local links, both YAML templates and archive contents checked. It returned CONDITIONAL PASS because the project license is absent and exact pinned/transitive dependency notices remain for review.

**Website follow-up** — Rebuild from the T17 wheel and sdist in dist/ with `python website/build.py`. Open `dist/site/index.html` or run `python -m http.server 8174 --bind 127.0.0.1 --directory dist/site`. The local site contains both downloads and the T16 recorded replay. Results compares five workloads and links to the compression failure replay. ZIP refreshed. Generated assets stay outside Git.

**Resume** — Obtain owner license choice, review dependency notices, rebuild archives and site, then repeat final review. No public deployment or release.
