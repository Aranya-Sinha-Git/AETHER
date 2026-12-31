"""Assemble the local site from reviewed distributions and the saved replay."""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from string import Template
import tomllib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist"


def build():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    version = project["version"]
    stem = project["name"].replace("-", "_") + "-" + version
    wheel = DIST / (stem + "-py3-none-any.whl")
    source = DIST / (stem + ".tar.gz")
    output = DIST / "site"
    output.mkdir(exist_ok=True)
    css = (HERE / "site.css").read_bytes()
    stylesheet = f"site-{sha256(css).hexdigest()[:12]}.css"
    (output / stylesheet).write_bytes(css)
    for path in (wheel, source, HERE / "site.js", HERE / "results.js", HERE / "walk.css", HERE / "walk.js",
                 ROOT / "demo/styles.css", ROOT / "demo/replay-data.js", ROOT / "demo/replay.js"):
        copyfile(path, output / path.name)
    checksums = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in (wheel, source))
    (output / "SHA256SUMS.txt").write_text(checksums, encoding="ascii", newline="\n")
    template = Template((HERE / "index.html").read_text("utf-8"))
    page = template.substitute(version=version, stylesheet=stylesheet, wheel=wheel.name, source=source.name,
                               size=f"{wheel.stat().st_size / 1024:.1f}")
    (output / "index.html").write_text(page, encoding="utf-8")
    # Ship only the public Cedar fields displayed by the offline walkthrough.
    evidence = json.loads((ROOT / "project/t10-end-to-end-evidence.json").read_text("utf-8"))
    fields = ("scenario", "question", "answer", "corpus_version", "cache_mode", "reason",
              "provider_calls", "upstream_prompt_tokens", "elapsed_ms")
    traces = {}
    for row in evidence["observations"]:
        context = row["context"]
        traces[row["scenario"]] = {
            **{key: row[key] for key in fields},
            "tokens": context["prompt_tokens"],
            "passages": len(context["selected_passage_ids"]),
            "budget": context["prompt_budget_tokens"],
            "compressed": context["compression_requested"],
        }
    walk = Template((HERE / "how-it-works.html").read_text("utf-8"))
    data = json.dumps(traces).replace("<", r"\u003c")
    (output / "how-it-works.html").write_text(
        walk.substitute(stylesheet=stylesheet, traces=data), encoding="utf-8")
    print(output / "index.html")


if __name__ == "__main__":
    build()
