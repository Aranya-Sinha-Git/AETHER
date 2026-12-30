# Current handover

**2026-12-30 - T13 verified.** Commit `36ea938` passed Windows CI run 52793139086 (both jobs) and the remote tip matched. T13 local GPU tests passed 5/5 on RTX 4060 Laptop / driver 621.47 / CUDA 13.5; the base CPU suite passed 107 with four GPU-only skips (111 total), with clean dependency checks in both environments. PyTorch stays in ignored `.venv-t13`, outside the base install. Evidence: `project/t13-gpu-evidence.json` and `project/t13-gpu-similarity.svg`.

Resident CUDA won 9/9 10k cells; query/results transfer with resident corpus also won 9/9. Cold full-corpus transfer won one of 18 cells. These are synthetic one-machine measurements. Resume at T14 local distributed cache: use a packaged hash ring and three processes, then test generation/version checks, one replica, mid-write worker loss, stale rejoin, remapping and recovery. Stop at Gate 3. Do not begin Phase 4 before the gate.
