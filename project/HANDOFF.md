# Current handover

**2026-12-30 - T11 verified.** Commit `86b1b17` is pushed to `main`; Windows CI 52782239887 passed and remote SHA matched. Win11 / CPython 3.13.6 focused 6/6, full CPU 102/102 and `pip check` clean. The fixed 60-request trace ran at 12, 24 and 48 kB caps. Three direct provider timing samples per item followed one warm-up; all finished normally. Payload peaks stayed within cap. Utility per byte saved the most measured provider time at 24 kB; LFU led at 48 kB. Raw inputs and results are in `project/t11-generation-costs.json` and `project/t11-eviction-study.json`.

The direct timings are from one CPU machine and exclude ASGI, retrieval, verification and cache lookup; avoided time remains a replay estimate. T11 changes no production eviction behavior. Resume at T12 HNSW comparison. Continue sequentially through T14 and stop at Gate 3; T12–T14 have not started.
