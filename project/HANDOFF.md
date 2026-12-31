# Current handover

**2026-12-31 — T17 verified; T18 publication readiness blocked after Gate 4 conditional pass.** T15 remains frozen: 1,620 observations, 6 configurations, 5 workloads, 0 HTTP errors, 0 approved semantic hits, 71.9–76.1% prompt-token reduction, lower accuracy on 2 workloads, and 2,238.3 MiB peak working set in a separate repeat. Do not tune against the blind dataset.

T16–T18 CI passed. Independent Gate 4 conditional pass: evidence matched, clean wheel demo passed 7/7. See docs/FINAL-AUDIT.md.

**Website** — At owner request, the existing `dist/site` was uploaded to https://aether-1000.netlify.app/ (Netlify deploy `6b35f784f5bb5d7651500e4d`, ready). Home and walkthrough returned HTTP 200 at the new address; the wheel returned 200 before the rename. The site publicly includes wheel and source archives; license and dependency-notice review remain outstanding. This is a one-off upload, not Git-connected deployment. Rebuild locally with `python website/build.py` using T17 archives in dist/.

**Wording follow-up** — Owner requested removal of experimental/testing-phase descriptions. Product, component, package description and local site wording updated; rebuilt wheel, sdist and site ZIP locally. Distribution identifier remains unchanged. Targeted build, metadata, ZIP integrity and JavaScript syntax checks passed; full clean-install review remains to be repeated.

**Installation guide** — Site now has five interactive installation steps with Windows PowerShell and macOS/Linux commands, copy and JavaScript-free fallback. Site build, JavaScript syntax and ZIP integrity passed; browser navigation and platform switch checked. macOS/Linux commands have not been executed on those systems.

**Resume** — Obtain owner license choice, review dependency notices, rebuild archives and site, then repeat final review. The website is public; no package registry release has occurred.
