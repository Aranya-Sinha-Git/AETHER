# T15 · Blind evaluation

## Frozen protocol

The original Cedar held-out answers were read before the T15 manifest was frozen and are excluded from confirmatory claims. The final manifest was frozen before an independent evaluator authored the replacement dataset. The dataset digest was committed in the data lock before this runner opened the dataset. A first draft with three old Cedar fact values was rejected before any evaluation.

| Artifact | SHA-256 |
| --- | --- |
| Run manifest v2 | `7322b84a7e05493d5a311045de4d10688a85bf016e7e863a4e2c17df8dcd4fb4` |
| Fresh synthetic blind set | `5d58a711cc6c2c20e92aa55147695a4f1ef6646aed14ab7d93cc10f02e73c8ad` |
| Primary raw evidence (Git LF bytes) | `1ae30f6efb6e9337a03d505202323b44b1be49f94cf9ce77d2cafaeeaed46562` |
| Memory instrumentation repeat (Git LF bytes) | `2216198062766132e34a6d3918fb9cc919c6e74bec9693e43bdcb31242e6bcfa` |

The Windows working copies use CRLF, so their raw-byte SHA-256 values are `75f13fd48e51bff949c58bc3b5067f911ec621dd2b5bde15934d9bd1b523fdc3` and `771305085b27311a21d1be45d4cb5e3d559bf45aafc3845cc800cbed96497a69`, respectively. The table uses the LF bytes committed by Git so another checkout can verify the same evidence without depending on line-ending settings.

The blind set contains 20 rule families, two versions per family, 160 labelled questions and 80 passages. It is synthetic and has not had human review. T08’s cosine 0.85, bidirectional entailment 0.90 and contradiction 0.05 thresholds stayed unchanged.

## Run and environment

The primary run used the six frozen configurations across five matched workloads, with three measured repeats. Cache-enabled configurations include separate cold and manifest-defined prefilled warm traces. It recorded 1,620 request observations in 1,542.5 seconds, with zero HTTP errors. The separate instrumentation repeat used the same manifest and dataset; all 1,620 matching outputs, statuses, cache decisions, provider calls, token counts and correctness flags matched the primary run. Its observations were not pooled.

The host was Windows 11 10.0.26300, CPython 3.13.6, Ryzen 7 7840HS, 16 GiB RAM and RTX 4060 Laptop. The model was Qwen2.5-1.5B-Instruct-GGUF revision `91cad51170dc346986eccefdc2dd33a9da36ead9`, SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`, llama.cpp Python 0.3.38, context 2048, four threads, zero GPU layers, temperature 0 and seed 0. MiniLM and DeBERTa revisions and runtime versions are recorded in the raw evidence.

The corrected Windows process counter measured a 2,238.3 MiB peak working set and 1,944.0 MiB peak pagefile use in the separate repeat. `nvidia-smi` reported 0 MiB before and after that run; GPU generation was disabled by the provider configuration. These observations apply to this process and machine only.

## Results

The table counts each distinct rule family once. The Wilson intervals are in the evidence JSON; repeated executions are not treated as independent examples.

| Workload | Families | Baseline exact / fact correct | Compression exact / fact correct | Verified cache exact / fact correct | Verified + compression exact / fact correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mostly unique | 20 | 7/20 · 14/20 | 6/20 · 13/20 | 7/20 · 14/20 | 6/20 · 13/20 |
| Paraphrase-heavy | 5 | 3/5 · 5/5 | 1/5 · 4/5 | 3/5 · 5/5 | 1/5 · 4/5 |
| Repeated exact | 5 | 5/5 · 5/5 | 5/5 · 5/5 | 5/5 · 5/5 | 5/5 · 5/5 |
| Skewed popularity | 2 | 2/2 · 2/2 | 2/2 · 2/2 | 2/2 · 2/2 | 2/2 · 2/2 |
| Changing version | 5 | 5/5 · 5/5 | 5/5 · 5/5 | 5/5 · 5/5 | 5/5 · 5/5 |

“Exact” means normalized answer equality. “Fact correct” follows the frozen rubric, including an explicit negative answer for near-miss questions. The small family counts, especially the five-family and two-family workloads, make these descriptive results only.

Cold exact caching avoided 15 of 30 provider calls in the repeated-exact trace and 24 of 30 in the skewed trace. It avoided none in the changing-version cold trace. Prefilled warm traces had 100% call avoidance because the protocol loads that same trace before measurement. These warm numbers do not represent arbitrary traffic.

Verified reuse recorded zero verified hits and zero incorrect verified hits. On the five direct/paraphrase pairs, protected facts matched and cosine ranged from 0.920 to 0.942, but all five frozen NLI decisions were `nli_ambiguous`; the T08 thresholds were not relaxed. Useful semantic coverage was therefore 0/15 measured opportunities in each cold verified paraphrase trace. The correct outcome was a fresh provider call.

Compression reduced generated prompt tokens by 71.9–76.1% across workloads. Exact-match quality fell from 7/20 to 6/20 families on the mostly-unique trace, and from 3/5 to 1/5 on paraphrase-heavy. The combined configuration had the same family-level quality as compression-only. Token savings did not preserve answer quality on this blind set.

In the mostly-unique matched trace, baseline P50/P95 client latency was 2,277/4,571 ms; compression-only was 1,227/1,534 ms. A prefilled verified-cache replay of the same trace measured 14.5/16.7 ms. This warm result is conditional on the manifest’s full-trace prefill. The offline cosine control nominated a same-family top-1 candidate for 51 of 162 available candidates; cosine never authorized reuse or changed provider answers.

## Worst failures reviewed

1. **Exception quantity changed under compression.** For the accessible-sessions exception, the labelled answer was 28 hours. Compression selected the correct exception passage, but the model answered 97 GB in both compressed configurations (9 failed observations across those configurations). This is a generation error despite correct evidence selection.
2. **Wrong exception quantity with full context.** For emergency maintenance, the labelled running-job exception was 64 jobs. The model answered 68 jobs in baseline, offline-cosine, exact-cache and verified-cache observations (18 failed observations). Full context did not prevent this quantity error.
3. **Near-miss polarity failure.** Asked whether the queued-job limit was more than 40 jobs, the model answered “Yes” and gave 40 or 44 jobs. All 27 observations of that independent question failed the frozen negation/fact rubric. Cache replay preserved the same bad output for exact repeats.

The primary run also had no HTTP failures. Answer correctness remains the main limitation: neither full context nor caching makes a fresh model answer correct, and compression worsened some exact-match results.

## Reproduction

Use the committed lock and installed optional model artifacts in the documented Windows environment:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_t15.py --validate-only
.\.venv\Scripts\python.exe scripts\evaluate_t15.py
.\.venv\Scripts\python.exe scripts\evaluate_t15.py --output project\t15-memory-repeat-evidence.json
.\.venv\Scripts\python.exe -m unittest tests.test_t15_evaluation -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

The full suite passed 125 tests with 8 optional tests skipped; `pip check` found no broken requirements. The first run’s process peak counter was unavailable because of an incorrect Windows API binding. The runner and regression test were fixed, and the same frozen trace was repeated only to measure that counter. Its raw output is in `project/t15-memory-repeat-evidence.json`; it was not used to increase the quality sample. The exact runner source hashes and run metadata are recorded in both evidence files. GitHub CI run 52820877798 exposed LF/CRLF conversion between frozen manifest and dataset hashes. The runner now accepts only equivalent LF/CRLF encodings, with a regression covering Windows checkout bytes. The repair passed all three jobs in Windows CI run 52822347180 on commit `1438f9a`.

## Limits

This is one small, independently authored synthetic corpus on one CPU machine and one quantized model. It is not human-reviewed, does not represent user documents, and does not estimate general answer quality. Repetition does not increase the number of independent families. GPU inference, held-out real-world corpora and broader semantic paraphrases remain unmeasured. Keep the negative results and do not tune T08 thresholds on this dataset.
