"""Assemble the local site from reviewed distributions and the saved replay."""
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
from shutil import copyfile
from string import Template
import tomllib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist"

WORKLOAD_EXAMPLES = {
    "mostly_unique": "rule-04:exception:v2:3",
    "paraphrase_heavy": "rule-06:paraphrase:v2:100",
    "repeated_exact": "rule-01:direct:v2:100",
    "skewed_popularity": "rule-11:direct:v2:100",
    "changing_version": "rule-16:direct:v2:100",
}

CONFIGURATIONS = {
    "baseline": "not_applicable",
    "exact_only": "cold",
    "compression_only": "not_applicable",
}


def evaluation_summary():
    evidence = json.loads((ROOT / "project/t15-evaluation-evidence.json").read_text("utf-8"))
    aggregate = {(r["workload"], r["configuration"], r["cache_state"]): r for r in evidence["aggregate"]}
    quality = {(r["workload"], r["configuration"], r["cache_state"]): r for r in evidence["independent_family_quality"]}
    examples = {
        (r["workload"], r["configuration"], r["cache_state"]): r
        for r in evidence["raw_observations"]
        if r["repetition"] == 0 and r["event_id"] == WORKLOAD_EXAMPLES.get(r["workload"])
    }
    workloads = {}
    for workload in WORKLOAD_EXAMPLES:
        modes = {}
        for mode, state in CONFIGURATIONS.items():
            key = (workload, mode, state)
            totals, counts, example = aggregate[key], quality[key], examples[key]
            modes[mode] = {
                "requests": totals["request_count"],
                "calls": totals["provider_calls"],
                "tokens": totals["paired_prompt_tokens"]["observed"],
                "families": counts["independent_families"],
                "exact": counts["all_questions_exact_match_families"]["successes"],
                "fact": counts["all_questions_fact_correct_families"]["successes"],
                "example": {field: example[field] for field in (
                    "question", "answer", "gold_answer", "evidence_ids", "fact_correct", "provider_calls",
                )},
            }
        workloads[workload] = modes
    return workloads


def showcase_data(traces, observations):
    cedar = run_path(str(ROOT / "src/aether/cedar.py"))
    rules = cedar["RULES"]
    passages = {}
    for rule in rules:
        main, exception = cedar["passage"]("v1", rule).split(" For ", 1)
        passage_id = rule["passage_ids"]["v1"]
        passages[passage_id] = main
        passages[f"{passage_id}.exception"] = f"For {exception}"

    full_key = "long documentation without compression"
    compressed_key = "same question with evidence compression"
    full_ids = observations[full_key]["context"]["selected_passage_ids"]
    retained_ids = set(observations[compressed_key]["context"]["selected_passage_ids"])
    by_id = {rule["id"]: rule for rule in rules}
    return {
        "traces": {key: traces[key] for key in (
            "first question", "identical question", "protected role change", "changed corpus version",
            full_key, compressed_key,
        )},
        "handbook": {
            "loginLimit": by_id["login_idle"]["values"]["v1"],
            "accessibleTimeout": by_id["login_idle"]["exception_value"],
            "studentGpuLimits": by_id["gpu_student"]["values"],
            "maintenanceNotice": by_id["maintenance"]["values"]["v1"],
        },
        "passages": [
            {"id": key, "text": passages[key], "retained": key in retained_ids} for key in full_ids
        ],
        "workloads": evaluation_summary(),
    }


def embedded_json(value):
    return json.dumps(value).replace("<", r"\u003c")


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
    for path in (wheel, source, HERE / "site.js", HERE / "showcase.js", HERE / "results.js",
                 HERE / "walk.css", HERE / "walk.js",
                 ROOT / "demo/styles.css", ROOT / "demo/replay-data.js", ROOT / "demo/replay.js"):
        copyfile(path, output / path.name)
    checksums = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in (wheel, source))
    (output / "SHA256SUMS.txt").write_text(checksums, encoding="ascii", newline="\n")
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
    (output / "how-it-works.html").write_text(
        walk.substitute(stylesheet=stylesheet, traces=embedded_json(traces)), encoding="utf-8")
    observations = {row["scenario"]: row for row in evidence["observations"]}
    showcase = showcase_data(traces, observations)
    handbook = showcase["handbook"]
    demo_content = Template((HERE / "demo-content.html").read_text("utf-8"))
    demo_context = {
        "showcase": embedded_json(showcase),
        "login_limit": handbook["loginLimit"],
        "accessible_timeout": handbook["accessibleTimeout"],
        "gpu_v1": handbook["studentGpuLimits"]["v1"],
        "gpu_v2": handbook["studentGpuLimits"]["v2"],
        "maintenance_notice": handbook["maintenanceNotice"],
    }
    home = Template((HERE / "index.html").read_text("utf-8"))
    (output / "index.html").write_text(home.substitute(
        version=version, stylesheet=stylesheet, wheel=wheel.name, source=source.name,
        size=f"{wheel.stat().st_size / 1024:.1f}",
        demo_content=demo_content.substitute(title_tag="h2", **demo_context),
    ), encoding="utf-8")
    demo = Template((HERE / "demo.html").read_text("utf-8"))
    (output / "demo.html").write_text(demo.substitute(
        version=version, stylesheet=stylesheet,
        demo_content=demo_content.substitute(title_tag="h1", **demo_context),
    ), encoding="utf-8")
    print(output / "index.html")


if __name__ == "__main__":
    build()
