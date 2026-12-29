# Current handover

**2026-12-29 - T09 implementation is locally verified; push and CI remain pending.** Compression splits stable source-ordered passages, retains explicit linked exceptions, combines BM25S 0.3.18 and MiniLM relevance/diversity, and counts prompts with the pinned llama.cpp formatter/tokenizer. Two Qwen Cedar examples used 297/716 and 320/717 tokens and matched full-context answers; the head baseline missed the later maintenance exception. This is a two-example smoke run, not a quality benchmark. Evidence: `project/t09-compression-evidence.json`.

Windows 11 / CPython 3.13.6 focused tests passed 8/8, local-provider tests 4/4, full CPU suite 87/87. A fresh `.[dev,compression]` install passed all 87 tests; fresh `pip check` and isolated import passed. Next, commit/push T09 and verify Windows CI.

**Next blocker:** local model caching. `create_app` currently restricts reuse to `FixtureProvider`. Before T10, validate and fingerprint the pinned GGUF, tokenizer/template and resolved generation settings; test real exact/semantic reuse, protected-fact isolation, expiry and invalidation. Do not claim local-model reuse until these checks pass.
