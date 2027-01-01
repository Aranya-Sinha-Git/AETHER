# Publication preparation checklist

The [recorded demo](https://aether-1000.netlify.app/demo) and [detailed walkthrough](https://aether-1000.netlify.app/how-it-works) are live. Package publication still requires the owner decisions and verification below.

## Blocked owner decisions

- [ ] Select the project's license and add the exact approved `LICENSE` text.
- [ ] Confirm ownership and redistribution rights for project content and the separately downloaded model, tokenizer and evaluation artifacts.
- [ ] Resolve the distribution name. The lookup for `aether-local-experiment` returned 404 on 2026-12-31; that does not reserve it.
- [ ] Explicitly authorize any package upload, website deployment or external application submission.

## Pre-publication verification

- [ ] Rebuild wheel and source distribution from the reviewed commit in a clean CPU environment.
- [ ] Run the bundled suite from the extracted source archive outside the checkout.
- [ ] Install the wheel outside the checkout and run `aether-demo` with no model download or runtime network access.
- [ ] Inspect wheel and source-archive contents for credentials, local paths, private traces, cache databases, model weights and unexpected files.
- [ ] Review [third-party dependency inventory](../THIRD-PARTY-NOTICES.md), exact pinned package notices and transitive dependencies.
- [ ] Recheck the repository and package registry name immediately before release.
- [ ] Confirm README claims against the committed T10/T15 evidence and preserve the T15 negative results.
- [ ] Verify the chosen destination, links and access controls after the owner authorizes publication.
- [ ] If hosting is approved, run keyboard, mobile, offline and privacy checks against the hosted copy.
- [ ] If package publication is approved, test the exact candidate artifact and registry install without uploading an unreviewed build.

## Prepared local assets

- README, architecture diagram, [support matrix](SUPPORT.md), contribution guide, issue forms, changelog, T15 report, local replay, recording outline, application paragraph and final audit.
- T17 package evidence: wheel/sdist build, source parity, offline wheel install, seven-check fixture walkthrough and package-content inventory.
- Gate 4 review: conditional pass; see [FINAL-AUDIT.md](FINAL-AUDIT.md). Publication is still blocked by the missing owner-selected license and unreviewed exact pinned/transitive dependency notices.
