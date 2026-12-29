# Current handover

**2026-12-29 - T07 local acceptance complete; push and CI pending.** Added exhaustive NumPy cosine search with trusted partition, source-revision and encoder-revision filters; stable-ID tie ordering; and a pinned optional FastEmbed MiniLM ONNX adapter. Model artifacts are verified and live outside the checkout. The encoder uses the pinned tokenizer without truncation and rejects inputs above 256 tokens.

Windows 11 / CPython 3.13.6 evidence is in `project/t07-embedding-evidence.json`. Focused retrieval tests passed 11/11 and the full CPU suite passed 60/60. The real Cedar example ranked the staff-role near-miss slightly above the student paraphrase, confirming retrieval alone cannot authorize reuse. No latency or quality claim is made.

**Resume:** Review the staged T07-only diff, commit and push `main`, verify the remote SHA and Windows CI, then mark T07 verified and begin T08. T08 must reject protected-role mismatches even at high similarity.
