# Current handover

**2027-01-01 — Hosted provider follow-up.** Added OpenAI, Anthropic and Gemini API adapters configured through `AETHER_PROVIDER`, `AETHER_PROVIDER_MODEL` and provider API-key environment variables; `AETHER_API_KEY` remains the separate gateway credential. The gateway stays on loopback. Hosted answers bypass cache and compression, and `/ready` checks configuration only. The static website is a recorded replay, not a provider UI. Updated generic product wording; preserved experiment provenance and the existing distribution name. See D07 and README.

Windows 11 / CPython 3.13.6: hosted mock tests 4/4, gateway tests 5/5, CPU suite 121 passed / 8 optional skips; `node --check website/showcase.js` passed. Actual online calls, model-specific options and credentials remain unverified. No package rebuild or website deployment was performed.

**Resume:** Run a controlled real API smoke test for each provider with owner-configured credentials and model IDs; review hosted model identity and token accounting before enabling caching or compression. Gate 4 remains conditional on the owner license choice, dependency notices and release checks. Preserve frozen T15 evaluation.
