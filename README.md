# AETHER · Local documentation assistant experiment

AETHER measures how much inference a local documentation assistant can avoid while keeping answers tied to the correct user, handbook version and evidence. The CPU-first Python gateway includes exact caching, conservative semantic verification, passage compression and a pinned local llama.cpp model.

## End-to-end demonstration

The [T10 evidence](project/t10-end-to-end-evidence.json) records a real Qwen run on public synthetic Cedar documentation. It shows an exact cache hit, a verified paraphrase hit, a protected-role miss, version and user isolation, full versus compressed answers, and a 20-request burst served with one provider call. For the maintenance question, compression reduced input from 721 to 292 tokens (59.5%) while retaining the expected answer.

Follow the [exact reproduction steps](docs/DEVELOPMENT.md#end-to-end-local-demonstration-t10). The run uses a CPU build on one Windows laptop; its small curated examples do not establish general answer quality or production performance. Model weights and private user prompts are not committed.

## Project map

- [Implementation and testing plan](IMPLEMENTATION.md) maps the 24-hour sprint, library choices, checks and fallback priorities.
- [Agent instructions](AGENTS.md) cover quality, scope, testing and handovers.
- [Specification](AETHER-Spec.md) defines expected behaviour and evidence.
- [Runbook](AETHER-Runbook.md) contains 18 tickets, recovery prompts and independent review instructions.
- [Progress](project/STATUS.md), [handover](project/HANDOFF.md) and [decisions](project/DECISIONS.md) carry state across sessions.
