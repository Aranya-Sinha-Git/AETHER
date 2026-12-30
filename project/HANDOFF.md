# Current handover

**2026-12-30 - T12 verified.** Optional FAISS 1.16.1 HNSW persists and reuses the saved graph when source revisions match, with filtered rebuild on stale sources. Win11 / CPython 3.13.6: HNSW focused 4/4, CPU 106/106 and `pip check` clean. Six seeded sweeps pass repeat-build, exact-oracle, save/reload and deletion checks. CI run 52788169703 passed both jobs on `a054b48`; remote tip matches. Evidence and limitations are in `project/t12-hnsw-evidence.json` and `docs/DEVELOPMENT.md`.

No >=0.95-recall HNSW speed win appeared on the synthetic 1k/10k vector trace, so keep it experimental. Resume at T13 GPU similarity. Local hardware reports an RTX 4060 Laptop GPU with driver 621.47; PyTorch is not installed. Select and verify a prebuilt CUDA wheel in an isolated optional extra, then run the matched CPU/GPU benchmark. Continue T14 afterward and stop at Gate 3. No Phase 4 work before the gate.
