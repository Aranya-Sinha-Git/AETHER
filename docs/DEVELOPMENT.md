# Development environment

The tested CPU baseline is Windows 11, CPython 3.13.6, pip 25.2 and setuptools 78.1.0. GPU and model packages are not required. The distribution name is provisional and must be checked before release.

With network access, create an isolated environment and install from source:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For offline installation, first build a wheel on a machine with setuptools 77 to 80 installed, then install the wheel into a fresh venv with `pip install --no-index --no-deps <wheel>`. Building from source in a fresh venv requires provisioned build dependencies even though the package itself has no runtime dependencies. From outside the checkout, run `python -I -c "import aether; print(aether.__file__)"` using the venv Python. The smoke test blocks socket creation and checks common GPU/model modules remain unloaded. CI configuration has not yet been run remotely.
