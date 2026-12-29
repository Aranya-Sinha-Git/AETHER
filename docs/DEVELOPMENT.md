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

Only `off` mode is available in T03 and is the default. Cache, compression, coalescing and cache administration are not yet implemented. Health reports process liveness; readiness separately reports provider availability and unavailable optional features. Do not use this fixture gateway as a general inference service.
