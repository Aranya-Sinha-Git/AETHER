# Current handover

**T18 documentation accuracy · 2027-01-01.** Reframed AETHER as middleware that routes documentation questions to a valid saved answer or inference. Updated README, homepage copy, package metadata, product spec, application summary and recording outline. Clarified the shipped boundary: `aether-serve` has exact reuse; hosted-provider mode bypasses reuse and compression; semantic verification and compression are in the separate local T10 integration. The website is a recorded replay. Added D44. Existing Cedar walkthrough and chart wording edits were preserved.

**Checks:** inspected `src/aether/gateway.py`, D07, README and `docs/DEVELOPMENT.md` against the claims. `python website/build.py` and `git diff --check` passed. No tests were run. Netlify production deploy `6b3786f3b999d251dc652546` is ready; the 25-file site staging folder excluded `.netlify` metadata. Production homepage returned HTTP 200 and contains the routing and hosted-provider copy. The previous Windows CPython 3.13.6 CPU suite was 121 passed / 8 optional skips; details remain in STATUS and T18 evidence.

**Resume:** Continue T18 only after the owner chooses a license and exact pinned/transitive dependency notices are reviewed. Hosted network calls and provider/model compatibility remain unverified. Preserve the frozen T15 evaluation.
