# Current handover

**2026-12-31 — T16 verified; T17 local checks pass, CI pending.** T15 remains frozen: 1,620 observations, six configurations, five workloads, zero HTTP errors, zero approved semantic hits, 71.9–76.1% fewer prompt tokens with compression, and lower exact-match family accuracy on two workloads. The separate repeat measured 2,238.3 MiB peak working set. Do not tune on this dataset. Its report uses Git LF evidence digests and lists Windows CRLF hashes separately.

T16 commit `98dfc43` has passed Windows CI run 52831433741. The four-scenario offline replay passed desktop, keyboard and narrow-layout checks; no hosted demo exists. T17 builds the wheel and sdist, installs the wheel offline outside the checkout, and passes the seven-check fixture walkthrough. `docs/T17-PACKAGING.md` has the file inventory and evidence. The installed service was started without a model: health 200, readiness 503 as expected, clear 200; no inference was run.

**Publication blocker:** there is no project license file. The PyPI name lookup returned 404 but does not reserve the name. No package was uploaded.

**Resume:** finish T17 records, commit/push only T17 files and records, verify Windows CI and remote SHA. Then complete T18 documentation and stop for the independent Gate 4 review. Do not publish.
