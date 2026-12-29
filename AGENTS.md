# AETHER contributor instructions

AETHER is a local middleware experiment for versioned documentation. The main question is how much inference we can avoid while still answering the correct question. A wrong cached answer is worse than a miss.

## Begin every session

1. Read this file, project/STATUS.md and project/HANDOFF.md. Check the actual workspace and existing changes. If these disagree with the notes, preserve work and reconcile the difference before editing.
2. Read the current phase in IMPLEMENTATION.md. Use AETHER-Runbook.md for the active ticket and acceptance checks. Read only the referenced sections of AETHER-Spec.md and relevant interfaces, tests and decisions. The spec defines product behaviour. The runbook defines sequencing. Follow explicit owner updates and record any changed assumptions.
3. Work on the assigned ticket only. If asked to continue, choose the first unblocked pending ticket within the current milestone. Begin at T01 in a new workspace. Stop at each review gate. For a review-only request, report findings without implementation edits.
4. Name the ticket, outcome, likely touched files and smallest test. Update the existing project records in place. Never reset the ledger during setup.

## GitHub updates

The owner selected [Aranya-Sinha-Git/AETHER](https://github.com/Aranya-Sinha-Git/AETHER) for project updates. Use `https://github.com/Aranya-Sinha-Git/AETHER.git` as `origin`. Routine ticket commits and pushes to this repository are authorised. Release publication, deployments, account changes and other destinations remain separate owner actions. Review-only sessions stay read-only.

1. Before the first sync, inspect remote HEAD and branches with `git ls-remote --symref https://github.com/Aranya-Sinha-Git/AETHER.git HEAD "refs/heads/*"`. A failed lookup does not establish an empty repository. If the remote has history, start from its default branch in a clean checkout and reconcile local files without overwriting either side. For a confirmed empty remote and unversioned folder, run `git init -b main` and `git remote add origin https://github.com/Aranya-Sinha-Git/AETHER.git`. Include the reviewed T01-T02 baseline in the first sync.
2. For existing checkouts, verify the fetch and push URLs with `git remote -v`, fetch origin and inspect branch status before editing. Never replace a conflicting remote or force-push. Use the project branch workflow if present.
3. After each completed implementation ticket, run its checks and update the project records. Stage only reviewed ticket files and records. Inspect `git diff --cached` for unrelated changes, secrets, environments, model weights, generated output and private traces. Commit with the ticket ID and summary, then push the intended branch to origin. Respect branch protection and review gates.
4. Verify the remote branch tip against `git rev-parse HEAD` using `git ls-remote origin refs/heads/<branch>`. Report branch, commit and sync outcome. If blocked, preserve local work and record the failure and next step in project/HANDOFF.md. Never report a local commit as pushed.

## Build small, reviewable changes

- Preserve user work and public contracts. Keep unrelated formatting, upgrades and refactors separate. Avoid destructive cleanup, history rewrites and publishing. Do not create paid resources.
- Start with a reproducer or acceptance example. Implement the smallest complete behaviour. Separate deterministic decisions from network, time, persistence and model I/O. Pass clocks, seeds and providers explicitly where tests need control.
- Prefer clear names, typed public boundaries, documented units and explicit errors. Explain tricky invariants and trade-offs in comments. Avoid broad exception suppression, speculative abstractions, silent fallbacks and placeholders that report success.
- Use project-relative paths and keep Windows and WSL paths distinct. Record the actual execution environment. A cloud worker cannot certify the owner's laptop.
- Keep CPU installation independent of CUDA, native compilation and model downloads. Use isolated environments, record dependency and model revisions, explain new dependencies and check redistribution permissions. Do not commit model weights, environments, secrets, raw private traces or generated caches.
- Prefer standard libraries, supported packages and frozen pretrained models. Write only AETHER policy, integration, fixtures and tests where needed. Check IMPLEMENTATION.md before adding dependencies. Document any gap and the smallest necessary adapter. Do not build an index, kernel, ranking engine or distributed framework from scratch.

## Protect answer correctness

- Treat scope as server-owned. Match user, tenant, generation, instructions, source content and version, model, tokenizer, policy and resolved settings before considering reuse. Only the final question may vary for semantic matching.
- Similarity nominates candidates. Verify protected facts and relationships before replay. Reject uncertain, stale, contradictory or truncated comparisons. Never turn a replay into a new semantic anchor.
- Recheck expiry and generation after slow work. Do not allow invalidated work to repopulate a cache. Keep waits bounded, release followers on every outcome and never hold a store transaction across inference.
- Preserve the full question, instructions, linked exceptions and passage provenance. Recount the final prompt using the actual tokenizer. Report impossible budgets explicitly.
- Keep trace data minimal. Never expose credentials, raw private prompts or cross-user identifiers. Use curated public examples in exported results.

## Prove the change

- Run the focused test first, then affected integration checks. Run the CPU suite at milestones. Use the repository's documented commands once they exist. Report exact commands, environment, pass/fail/skip counts and missing prerequisites.
- Pair a positive control with a near-miss. For cache work include different users, changed documents, expiry and delayed invalidation. For asynchronous work include timeout and cancellation. For numerical backends include invalid inputs, odd shapes, ties and comparison with the CPU oracle.
- Never delete a failing assertion, loosen a threshold after seeing held-out results, substitute fixtures for hardware checks or silently skip a failing path. If checks cannot run, mark them unrun and identify the remaining evidence.
- Compare matched inputs, seeds and settings. Separate warm and cold runs, synthetic and real inference, GPU kernel and transfer-inclusive timings. Save sample counts, failures, raw observations and run metadata. A zero denominator is undefined. Report regressions and negative results.
- Keep benchmarks off the default path until they meet acceptance checks. Avoid performance claims in the README without a reproducible run. Do not describe the local cluster as a multi-host deployment.

## Handover and context limits

- Use targeted searches and compact failure excerpts. Avoid pasting whole logs or rereading the entire repository. After two unsuccessful repair attempts, checkpoint the smallest reproduction and remaining uncertainty. Do not start unrelated repairs.
- Update project/STATUS.md with evidence, then replace the current summary in project/HANDOFF.md. Append material decisions to project/DECISIONS.md. Keep the handover under 250 words and include a precise resume point.
- Mark verified only when every acceptance check has evidence. Distinguish deferred work from blocked work. Stop after the ticket unless the owner has requested a longer batch. At T05, T10, T14 and T18, use the runbook's independent review prompts.
- End with the ticket, changes, checks, remaining risks and next action. Never claim a commit, installation, publication or benchmark that did not happen.
