# Contributing

Thanks for helping improve AETHER. The project optimizes for safe reuse: a wrong cached answer is worse than a cache miss. Keep changes small, preserve public request behavior, and report limits with results.

## Before changing code

1. Read [AGENTS.md](AGENTS.md), [project status](project/STATUS.md), [handover](project/HANDOFF.md), and the active ticket in [AETHER-Runbook.md](AETHER-Runbook.md).
2. Work on one ticket and keep evaluation thresholds and the T15 blind dataset frozen. Do not tune or add examples based on blind labels.
3. Start with a reproducer and a nearby negative control. For cache work, include user/scope, source change, expiry and invalidation cases. For concurrency work, include cancellation or timeout.
4. Avoid generated model weights, environments, cache files, private traces and credentials in commits.

## Local checks

Use Windows PowerShell on the verified environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[dev,compression]"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

For documentation-only changes, run `git diff --check`. For package changes, follow [T17 packaging steps](docs/T17-PACKAGING.md) and test the installed wheel from outside the checkout. Optional HNSW and cluster tests use their separate extras. Do not report an optional environment as tested unless you ran it.

## Pull requests and issues

Explain the user-visible behavior, the smallest reproduction, checks actually run, and any remaining risks. For numerical or performance work, include seeds, matched inputs, sample counts and raw evidence. Keep synthetic, model-generated and human-reviewed results clearly labeled.

Use the issue templates for bugs and evaluation concerns. Never attach private documents or raw user prompts; include a minimal synthetic reproduction instead. The project currently has no `LICENSE` file. Until the owner selects one, do not redistribute project code or present a release as ready for publication.
