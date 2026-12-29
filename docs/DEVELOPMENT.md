# Development environment

The tested CPU baseline is Windows 11, CPython 3.13.6, pip 25.2 and setuptools 78.1.0. GPU and model packages are not required. The distribution name is provisional and must be checked before release.

With network access, create an isolated environment and install from source:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For offline installation, first build a wheel on a machine with setuptools 77 to 80 installed, then install the wheel into a fresh venv with `pip install --no-index --no-deps <wheel>`. Building from source in a fresh venv requires provisioned build dependencies even though the package itself has no runtime dependencies. From outside the checkout, run `python -I -c "import aether; print(aether.__file__)"` using the venv Python. The smoke test blocks socket creation and checks common GPU/model modules remain unloaded. CI configuration has not yet been run remotely.

## Fixture gateway

Install `.[dev]` for gateway tests; `.[gateway]` installs its runtime libraries. Construct the ASGI application with `aether.gateway.create_app(FixtureProvider(), api_key=...)`, provide the key from local configuration and bind the server to localhost. No server entry point is provided yet.

The only configured model is `cedar-fixture`. Corpus versions are `v1` (default) and `v2`. Only exact Cedar fixture questions are supported. The fixture is synthetic: it accepts system text and temperature but does not interpret instructions or sample. It counts whitespace-separated words as simulated tokens, without model-specific framing; `max_tokens` truncates that simulated output. Usage reflects those simulated counts, not billing or a real model tokenizer. Defaults are temperature 0 and max_tokens 256. Responses identify truncation with `finish_reason=length`.

Without a cache configured, mode defaults to `off`. To enable exact caching, construct `ExactCache(path, ttl=900)` and pass it as `cache`; exact mode becomes the default. Only the built-in deterministic fixture with temperature zero is eligible. Complete responses are stored; truncated and failed responses bypass writes. `off` disables cache lookup and writes, and stochastic settings bypass it. Responses report cache status and original simulated usage; `aether.upstream_usage` is zero on a hit. A cache error falls back to fresh inference.

For multiple local identities, pass `credentials={secret: (tenant, user, is_admin)}` in server configuration instead of `api_key`. `DELETE /admin/cache` requires an administrator credential from a loopback peer, takes no namespace input, and clears only that identity's resolved tenant/user scope. Keep secrets out of source files. Cache records include fixture questions and answers: protect the SQLite file. Expired records are removed during cache operations and periodically while the ASGI lifespan is running; while the service is stopped, deletion resumes when it starts again. SQLite backups and underlying storage may retain deleted bytes and require separate management. Fixture requests use a per-request source snapshot and recheck the live source before reuse or delivery. Followers also recheck generation and expiry. Corrupt or legacy cache records are rejected and fresh inference is used; legacy records are replaced on a later miss. The unkeyed record checksum detects accidental changes but does not protect against a malicious local writer. Health reports liveness and readiness reports configured feature availability. Eligible same-scope, same-generation misses share bounded provider work. Waiter cancellation does not cancel shared work; a generation change rejects invalidated followers. Mode `off` disables coalescing.

## Synthetic exact-reuse demonstration

Run `.venv\Scripts\python.exe scripts/demo_exact.py`. This uses the deterministic Cedar fixture, not a real model. In the recorded Windows CPython 3.13.6 run, a warm-up preceded three measured, cold-database repetitions per mode; each burst had 20 matching requests and an artificial 0.1-second fixture delay. The raw observations and per-request statuses are in [t05-demo.json](../project/t05-demo.json).

| Mode | Provider calls in each burst | Follow-up |
|---|---:|---|
| off | 20, 20, 20 | bypass |
| exact with coalescing | 1, 1, 1 | exact hit |

These are fixture call counts, not real-inference performance or answer-quality evidence.

The Gate 1 repair demonstration was repeated on Windows CPython 3.13.6 with the same three-repetition fixture setup. Each 20-request burst produced 20 calls in `off` mode and one call in `exact` mode, with zero failed responses; see [gate1-repair-demo.json](../project/gate1-repair-demo.json) for source hashes and raw observations.

Gate 1 expiry repair: exact hits and coalesced followers recheck cache authority and expiry after slow processing. Cache writes check the request's monotonic deadline and avoid retaining a late write. The hosted Windows CI timeout-recovery test previously used a 30 ms budget encompassing inference and SQLite; two CI runs returned 504 on the retry. A local controlled slow-write reproduction also returned 504 after 71 ms and exposed a late cache write. The test now uses 300 ms with a 2 s delayed provider, preserving its delay-to-timeout ratio and success/failure assertions; this is not evidence of the precise hosted-run bottleneck.

Gate 1 concurrency repair: SQLite cache operations execute in worker threads under the request deadline. A cancelled or timed-out request can leave a worker running briefly; writes carry a monotonic deadline and recheck before publication. A separate SQLite guard file (`<cache-path>.guard`) coordinates cache API readers and writers across processes until a late commit is either accepted or removed. Keep both files together and use the cache API from every process; direct SQL reads and writers that bypass the guard are not supported. Fixture source content is checked again after the final cache validation.

Gate 1 replay authorization: final source, generation and expiry validation run under the publication guard, without inference inside the guard. A concurrent clear waits for that validation to finish; a replay may linearize immediately before an overlapping clear. The final expiry clock check runs after source fingerprinting. Existing cache API calls must use the same guard file.
