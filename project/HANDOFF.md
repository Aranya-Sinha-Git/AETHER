# Current handover

**2026-12-29 — T02 verified; T03 unblocked.** Cedar contains 20 fictional rules across 19 families, split 16 development / 4 held-out rules before tuning, two versions, passage IDs and four templated question forms per rule. Fixture output is synthetic. Student/staff GPU limits are 2/6 hours in v1 and student is 3 in v2. The data is small and templated, not independent semantic-quality evidence. Provider tests cover repeatability, delay, timeout and incomplete output.

Windows 11, CPython 3.13.6. The existing `.venv` now contains setuptools 80.10.2, FastAPI 0.170.1, Pydantic 2.14.4, uvicorn 0.58.0, httpx 0.29.0 and openai 3.76.1. `python -m pip check` reported no broken requirements and imports succeeded, using `.venv\Scripts\python.exe`. These are observed versions, not yet declared project pins. Network access and installation from a clean environment remain unverified. The last full CPU suite passed 3/3; CI has not run remotely.

**GitHub checkpoint (D08)** - Follow AGENTS.md GitHub updates for Aranya-Sinha-Git/AETHER. Git could not resolve github.com and git init was denied access to .git. No local repository, commit or push. Retry remote inspection in a Git-enabled environment with network access and reconcile the T01-T02 baseline before pushing.

**Resume** - T03 remains unblocked locally. Pin compatible gateway and client dependencies, write S3 acceptance tests, implement and validate. T04, T05 and gate 1 have not started.
