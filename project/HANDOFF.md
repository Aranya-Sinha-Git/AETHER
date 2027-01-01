# Current handover

**2027-01-01 — T18 product wording and download name verified locally.** The wheel and source archive use `aether-local`. Windows 11 / CPython 3.13.6: a fresh wheel install and extracted suite passed 121 tests with four CUDA skips. The installed walkthrough passed 7/7 and `pip check` was clean. See [T17 packaging](../docs/T17-PACKAGING.md).

**Website** — The verified 15-file bundle is `dist/AETHER-website-0.1.0.zip`. Production serves deploy `6b3608a50c2ebf9be74c54bd` from `4ff126c`, with the previous download filenames. The Powered by Netlify badge is off in the live project settings, verified in a fresh Chrome tab. The checklist links to the [demo](https://aether-1000.netlify.app/demo) and [walkthrough](https://aether-1000.netlify.app/how-it-works). The macOS/Linux install commands remain unrun on those platforms.

**T15** — The evaluation remains frozen. It recorded 1,620 observations, zero HTTP errors, zero approved semantic hits, 71.9–76.1% prompt-token reduction and lower accuracy on two workloads. Do not tune against the blind dataset.

**Resume** — Gate 4 remains conditional. Obtain the owner license choice, review pinned and transitive dependency notices, and repeat the release checks for the exact distribution candidates. Replacing the public downloads requires a separately authorized deployment.
