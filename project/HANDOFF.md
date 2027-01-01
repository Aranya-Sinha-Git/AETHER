# Current handover

**2027-01-01 — T18 product wording and download name verified locally.** The wheel and source archive use `aether-local`. Windows 11 / CPython 3.13.6: a fresh wheel install and extracted suite passed 121 tests with four CUDA skips. The installed walkthrough passed 7/7 and `pip check` was clean. See [T17 packaging](../docs/T17-PACKAGING.md).

**Website** — [Production](https://aether-1000.netlify.app/) serves deploy `6b376c35279b29506c59237c` from the 15-file bundle built at `522893d`. All 15 paths returned HTTP 200 and the two `aether-local` downloads matched the bundle checksums. Chrome verified both platform commands and the badge stayed off. The macOS/Linux commands remain unrun on those systems.

**T15** — The evaluation remains frozen. It recorded 1,620 observations, zero HTTP errors, zero approved semantic hits, 71.9–76.1% prompt-token reduction and lower accuracy on two workloads. Do not tune against the blind dataset.

**Resume** — Gate 4 remains conditional. Obtain the owner license choice, review pinned and transitive dependency notices, and repeat the release checks for the exact distribution candidates before a package registry release.
