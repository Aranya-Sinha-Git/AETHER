# Current handover

**2026-12-29 — T02 verified; T03 unblocked.** Cedar contains 20 fictional rules across 19 families, split 16 development / 4 held-out rules before tuning, two versions, passage IDs and four templated question forms per rule. Fixture output is synthetic. Student/staff GPU limits are 2/6 hours in v1 and student is 3 in v2. The data is small and templated, not independent semantic-quality evidence. Provider tests cover repeatability, delay, timeout and incomplete output.

Windows 11, CPython 3.13.6. The existing `.venv` now contains setuptools 80.10.2, FastAPI 0.170.1, Pydantic 2.14.4, uvicorn 0.58.0, httpx 0.29.0 and openai 3.76.1. `python -m pip check` reported no broken requirements and imports succeeded, using `.venv\Scripts\python.exe`. These are observed versions, not yet declared project pins. A fresh local network install remains unverified. Cedar passed 2/2 and the full local CPU suite passed 3/3.

**GitHub checkpoint (D08)** - The remote had no refs. Initialized main, pushed the T01–T02 baseline to Aranya-Sinha-Git/AETHER and verified origin/main matched local commit `0ee4d3f`. Windows CI passed installation and tests. The starter README predates implementation. Use STATUS.md for ticket progress.

**Resume** - T03 remains unblocked locally. Pin compatible gateway and client dependencies, write S3 acceptance tests, implement and validate. T04, T05 and gate 1 have not started.
