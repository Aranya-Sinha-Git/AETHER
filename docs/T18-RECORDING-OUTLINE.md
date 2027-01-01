# 60–90 second recording outline

This is a recording plan; no video has been recorded or published.

| Time | Screen and narration |
| --- | --- |
| 0–10 s | Show the project title and question: “Can this prompt use a verified saved answer, or does it need inference?” State that AETHER routes documentation questions between those paths. |
| 10–24 s | Run the offline `aether-demo` command. Show the first exact miss, repeated exact hit, cache clear and fresh miss. Say this section uses a deterministic fixture, not a model. |
| 24–38 s | Open `demo/index.html` locally. Select the version-change or near-miss scenario and toggle original versus selected context. Show the saved decision and answer checks. |
| 38–55 s | Open the T15 result summary. Show 1,620 observations, zero HTTP errors, 71.9–76.1% fewer prompt tokens and zero approved semantic hits. |
| 55–70 s | Show the two workloads with lower exact-match family accuracy after compression and the 2,238.3 MiB peak from the separate repeat. Explain that token savings did not preserve answer quality everywhere. |
| 70–85 s | Show the architecture and support matrix. Describe the synthetic data and point viewers to the [recorded demo](https://aether-1000.netlify.app/demo). |

Use only repository files and synthetic examples. Do not show private documents, model weights, credentials, local usernames or unredacted environment paths. Keep the original trace and the separate memory repeat clearly labeled.
