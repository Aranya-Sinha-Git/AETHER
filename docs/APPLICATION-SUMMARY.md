# Application project summary

I built AETHER, CPU-first Python middleware that reduces repeated inference for local documentation assistants. AETHER scopes cached answers to the user and document version, verifies candidate semantic matches, and selects supporting passages for shorter prompts. I implemented the gateway and cache policy, local model integration, retrieval and verification adapters, compression, evaluation, replay and packaging. In a synthetic evaluation on one Windows laptop, 1,620 observations across six configurations and five workloads produced zero HTTP errors. Compression reduced prompt tokens by 71.9–76.1% and lowered exact-match family accuracy on two workloads. The verifier approved zero semantic hits.

[Recorded demo](https://aether-1000.netlify.app/demo) · [Evaluation report](T15-EVALUATION.md)
