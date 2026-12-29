# Current handover

**2026-12-29 - T08 verified reuse is locally complete; CI pending.** The pinned Apache-2.0 MiniLM and DeBERTa models run on Windows 11 / CPython 3.13.6. Protected facts, bidirectional NLI thresholds, four development-supported topics, authoritative candidate reads and final source/generation/expiry authorization are implemented. Evidence: `project/t08-verification-evidence.json` and `project/t08-gateway-demo.json`. The development-only run accepted 4 of 15 reviewed paraphrases and refused inflated-score near-misses and exceptions for all 15 families. This synthetic split is not held-out quality evidence.

Focused T08 tests passed 18/18; the full CPU suite passed 78/78; `pip check` is clean. The real gateway demo returned one verified paraphrase hit and refused a student/staff role change; 3 provider calls across 4 requests. Optional models remain outside Git.

**Major integration blocker:** `create_app` currently makes only `FixtureProvider` cache-eligible. T06 `LocalLlamaProvider` cannot use exact or verified reuse. T10 requires the local model, cache and compressor together, so T10 cannot pass until AETHER validates and fingerprints the pinned GGUF, tokenizer and resolved generation settings, or the owner explicitly re-scopes T10.

**Resume:** verify the T08 Windows CI run and remote SHA. Then start T09 (compression); before T10, implement and test pinned local-model cache eligibility. Do not claim real-model cache reuse meanwhile.
