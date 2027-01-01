# Current handover

**2027-01-01 — T18 product wording and download name verified locally.** The wheel and source archive use `aether-local`. Windows 11 / CPython 3.13.6: a fresh wheel install and extracted suite passed 121 tests with four CUDA skips. The installed walkthrough passed 7/7 and `pip check` was clean. See [T17 packaging](../docs/T17-PACKAGING.md).

**Website** — The full [interactive demo](https://aether-1000.netlify.app/#try-demo) is below homepage installation. The standalone page and detailed walkthrough still work. Production deploy `6b376eb23fa7bec6cfa3064a` is verified. All 15 paths returned HTTP 200, the `aether-local` downloads matched their checksums, and Chrome verified the inline replay and badge absence. The macOS/Linux commands remain unrun on those systems.

**T15** — The evaluation remains frozen. It recorded 1,620 observations, zero HTTP errors, zero approved semantic hits, 71.9–76.1% prompt-token reduction and lower accuracy on two workloads. Do not tune against the blind dataset.

**Resume** — Gate 4 remains conditional. Obtain the owner license choice, review pinned and transitive dependency notices, and repeat the release checks for the exact distribution candidates before a package registry release.
