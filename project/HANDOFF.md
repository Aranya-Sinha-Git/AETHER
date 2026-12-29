# Current handover

**2026-12-29 - T06 local inference implemented; CI and push are the remaining checkpoint.** `LocalLlamaProvider` wraps llama.cpp, forwards the model's embedded chat template and measured tokenizer usage, exposes model readiness through `/ready`, and keeps timed-out native work serialized. The optional `models` extra pins llama-cpp-python 0.3.38; the fixture-only base remains model-free.

The selected Apache-2.0 Qwen2.5-1.5B Q4_K_M GGUF is pinned by repository revision and SHA-256. Downloaded weights live under `%LOCALAPPDATA%\Aether\models`, outside Git. Real Windows CPython 3.13.6 evidence: supported question and unanswerable case both passed; direct token counts 74/10 and 75/10; peak working set 1714.8 MiB and pagefile usage 1432.8 MiB. The actual gateway returned readiness 200 and completion 200 with model identity and tokenizer usage. The smaller 0.5B candidate hallucinated on the unanswerable case; both outputs are preserved in `project/t06-inference-evidence.json`. These two prompts do not establish general answer quality or performance.

Focused local provider tests passed 3/3 and the Windows CPU suite passed 49/49. The optional CPU wheel installed; no CUDA or GPU inference was used. CI and remote sync remain pending.

**Resume:** finish the T06 commit, push `main`, verify its remote SHA and Windows CI, then stop. T07 is the next ticket; read its runbook and S4-S5 before beginning.
