# Current handover

**2027-01-01 — T18 source archive repair verified locally.** `dist/aether_local_experiment-0.1.0.tar.gz` includes the fixtures and support code needed by its tests. Windows 11 / CPython 3.13.6: installed the rebuilt wheel in a fresh environment and tested from the extracted archive. 121 passed, four CUDA skips, zero failures. Focused CUDA 5/5, fixture CLI 7/7, and `pip check` clean. See [T17 packaging](../docs/T17-PACKAGING.md) for commands and the archive checksum.

**Website** — The checklist links to the live [demo](https://aether-1000.netlify.app/demo) and [walkthrough](https://aether-1000.netlify.app/how-it-works). Both returned HTTP 200. Production still serves deploy `6b3608a50c2ebf9be74c54bd` from `4ff126c`. The rebuilt archive is local. The macOS/Linux install commands remain unrun on those platforms.

**T15** — The evaluation remains frozen. It recorded 1,620 observations, zero HTTP errors, zero approved semantic hits, 71.9–76.1% prompt-token reduction and lower accuracy on two workloads. Do not tune against the blind dataset.

**Resume** — Gate 4 remains conditional. Obtain the owner license choice, review pinned and transitive dependency notices, and repeat the release checks for the exact distribution candidates. Replacing the public downloads requires a separately authorized deployment.
