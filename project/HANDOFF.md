# Current handover

**2026-12-31 — T17 verified; T18 active.** T15 remains frozen: 1,620 observations, 6 configurations, 5 workloads, 0 HTTP errors, 0 approved semantic hits, 71.9–76.1% prompt-token reduction, accuracy loss on 2 workloads, and a separate 2,238.3 MiB peak working-set repeat. Do not tune against the blind dataset.

T16 commit `98dfc43` passed CI 52831433741; the local replay has four scenarios and no hosted URL. T17 commit `30df629` is pushed to `main`; CI 52833622997 passed on the exact SHA. Wheel/sdist build, source parity 17/17, clean offline wheel walkthrough 7/7, loopback service smoke, CPU 117 passed / 8 optional skips, and `pip check` passed. Evidence: `docs/T17-PACKAGING.md`.

T18 is preparing the evidence-led README, support matrix, contributor workflow, issue templates, dependency notices, changelog, recording outline, application description, and publication checklist. A project license is still absent. Do not upload a package, deploy a demo, or invent a public application URL.

**Resume:** complete T18 docs and trace claims against committed evidence; rerun the clean CPU walkthrough and suite; request independent read-only Gate 4 review; fix only confirmed blockers, then update records and push. Publication remains a separate owner action after license selection.
