{
  const explorer = document.querySelector(".results-explorer");
  const workload = explorer.querySelector("#workload-select");
  const chart = explorer.querySelector("#workload-chart");
  const caseStudy = explorer.querySelector(".case-study");
  const replayLink = caseStudy.querySelector("#replay-case");
  const stackedResults = matchMedia("(max-width: 700px)");
  const format = new Intl.NumberFormat("en-US");
  const configurations = {
    baseline: "Baseline",
    exact_only: "Exact cache (cold)",
    compression_only: "Compression only",
  };
  const metrics = [
    { key: "calls", label: "Model calls", denominator: row => row.requests },
    { key: "tokens", label: "Prompt tokens sent", denominator: row => row.tokens },
    { key: "exact", label: "Question groups with exact answers", denominator: row => row.families },
    { key: "fact", label: "Question groups with all required facts right", denominator: row => row.families },
  ];
  let selectedMode = "compression_only";
  let selectedMetric = "fact";

  function showExample(mode, metric) {
    selectedMode = mode;
    selectedMetric = metric;
    const chosen = showcase.workloads[workload.value][mode].example;
    caseStudy.querySelector("#case-title").textContent = configurations[mode];
    caseStudy.querySelector("#case-question").textContent = chosen.question;
    caseStudy.querySelector("#case-answer").textContent = chosen.answer;
    caseStudy.querySelector("#case-expected").textContent = chosen.gold_answer;
    const verdict = chosen.fact_correct ? "Fact correct" : "Fact incorrect";
    const route = chosen.provider_calls === 0 ? "Saved answer" : "One model call";
    caseStudy.querySelector("#case-outcome").textContent = `${verdict} · ${route} · ${chosen.evidence_ids.join(", ")}`;
    caseStudy.dataset.correct = String(chosen.fact_correct);
    replayLink.hidden = workload.value !== "mostly_unique" || mode !== "compression_only";
    chart.querySelectorAll("button").forEach(button => {
      const selected = button.dataset.mode === mode && button.dataset.metric === metric;
      button.setAttribute("aria-pressed", String(selected));
    });
  }

  function renderWorkload() {
    const rows = showcase.workloads[workload.value];
    const baseline = rows.baseline;
    explorer.querySelector("#workload-summary").textContent =
      `${baseline.requests} requests across three runs. The baseline calls the model every time. Exact caching starts with an empty cache. Each question group covers one handbook rule; it counts as correct only if every question in that group passes.`;
    chart.replaceChildren(...metrics.map(metric => {
      const group = document.createElement("section");
      group.className = "metric-group";
      const heading = document.createElement("h4");
      heading.id = `metric-title-${metric.key}`;
      heading.textContent = metric.label;
      group.append(heading);
      for (const [mode, label] of Object.entries(configurations)) {
        const row = rows[mode];
        const value = row[metric.key];
        const denominator = metric.denominator(baseline);
        const bar = document.createElement("button");
        bar.type = "button";
        bar.className = "metric-bar";
        bar.dataset.mode = mode;
        bar.dataset.metric = metric.key;
        bar.setAttribute("aria-controls", "recorded-case");
        bar.setAttribute("aria-describedby", heading.id);
        const name = document.createElement("span");
        name.textContent = label;
        const track = document.createElement("span");
        track.className = "bar-track";
        track.setAttribute("aria-hidden", "true");
        const fill = document.createElement("span");
        fill.style.width = `${100 * value / denominator}%`;
        track.append(fill);
        const count = document.createElement("strong");
        count.textContent = metric.key === "tokens" ? format.format(value) : `${value}/${denominator}`;
        bar.append(name, track, count);
        bar.addEventListener("click", () => {
          showExample(mode, metric.key);
          if (stackedResults.matches) {
            caseStudy.focus({ preventScroll: true });
            caseStudy.scrollIntoView({ block: "start" });
          }
        });
        group.append(bar);
      }
      return group;
    }));
    showExample(selectedMode, selectedMetric);
  }

  workload.addEventListener("change", renderWorkload);
  caseStudy.querySelector(".case-back").addEventListener("click", () => {
    chart.querySelector('[aria-pressed="true"]').focus();
  });
  replayLink.addEventListener("click", () => {
    document.querySelector("#scenario-select").value = "compression-exception";
    const mode = document.querySelector("#configuration-select");
    mode.value = "compression_only";
    mode.dispatchEvent(new Event("change"));
    const toggle = document.querySelector("#compare-toggle");
    if (toggle.getAttribute("aria-pressed") === "false") toggle.click();
  });
  renderWorkload();
  explorer.hidden = false;
}
