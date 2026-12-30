# Current handover

**2026-12-30 - T13 local verification complete; CI pending.** T12 is verified, with CI 52788169703 passing both Windows jobs on `a054b48`. T13 keeps Torch out of the default install and uses isolated `.venv-t13` with PyTorch 2.16.0+cu135. RTX 4060 Laptop / driver 621.47 / CUDA 13.5: focused GPU tests 5/5; the default CPU suite passed 107 with four GPU-only skips (111 total); both dependency checks are clean. Evidence: `project/t13-gpu-evidence.json` and `project/t13-gpu-similarity.svg`.

All 18 workloads passed the float64 oracle at 1e-4 tolerance; worst CUDA error was 1.264e-7. Resident CUDA beat NumPy in 6/9 1k cells and 9/9 10k cells. Query/results transfer with a resident corpus won 5/9 and 9/9; cold full-corpus transfer won 1/18. These are one-machine synthetic matrix timings. Resume by reviewing the T13 diff, pushing and verifying CPU CI, then mark T13 verified. Continue T14 and stop for Gate 3. Do not begin Phase 4 before the gate.
