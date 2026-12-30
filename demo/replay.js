(function () {
  "use strict";

  const data = window.AETHER_REPLAY;
  const scenarioSelect = document.getElementById("scenario-select");
  const configurationSelect = document.getElementById("configuration-select");
  const compareToggle = document.getElementById("compare-toggle");
  const output = document.getElementById("replay-output");
  const evidenceHash = document.getElementById("evidence-hash");
  let compareEnabled = false;

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function metric(label, value) {
    const item = element("div");
    item.append(element("dt", "", label), element("dd", "", value));
    return item;
  }

  function statusText(trace) {
    if (trace.factCorrect) return { label: "Fact correct", className: "good" };
    return { label: "Fact incorrect", className: "bad" };
  }

  function traceCard(event, trace, configKey, index) {
    const card = element("article", "answer-card");
    const heading = element("div", "card-heading");
    heading.append(element("span", "", index === undefined ? "Recorded answer" : `Version ${event.version}`));
    const status = statusText(trace);
    heading.append(element("span", `status ${status.className}`, status.label));
    card.append(heading);
    card.append(element("p", "question", trace.question));
    card.append(element("p", `answer-text ${trace.factCorrect ? "correct" : "incorrect"}`, trace.answer));
    const gold = element("div", "gold-answer");
    gold.append(element("strong", "", "Expected answer"), document.createTextNode(trace.goldAnswer));
    card.append(gold);
    if (index !== undefined) card.dataset.version = event.version;
    return card;
  }

  function metricsCard(trace) {
    const card = element("section", "metrics-card");
    card.append(element("div", "card-heading", "Recorded request details"));
    const list = element("dl", "metrics");
    list.append(
      metric("Cache decision", `${trace.cache} · ${trace.reason}`),
      metric("Provider calls", String(trace.providerCalls)),
      metric("Prompt tokens", String(trace.promptTokens)),
      metric("Client time", `${trace.latencyMs} ms`),
      metric("Context strategy", trace.strategy.replaceAll("_", " ")),
      metric("Cache state", trace.cacheState.replaceAll("_", " ")),
    );
    card.append(list);
    card.append(element("p", "reason-line", `Recorded source evidence: ${trace.evidenceIds.join(", ")}.`));
    return card;
  }

  function selectedTrace(event, configKey) {
    return event.traces[configKey] || event.traces.baseline;
  }

  function contextPreview(scenario, event, trace) {
    const preview = element("div", "context-preview");
    preview.append(element("p", "context-caption", `Selected passages: ${trace.selectedPassageIds.length} total. Showing this scenario's source passages.`));
    const visiblePassages = scenario.passages.filter((passage) =>
      passage.version === event.version && trace.selectedPassageIds.includes(passage.id),
    );
    if (!visiblePassages.length) {
      preview.append(element("p", "context-passage", "No source passage from this scenario was selected."));
      return preview;
    }
    for (const passage of visiblePassages) {
      preview.append(element("p", "context-passage", `${passage.id}: ${passage.text}`));
    }
    return preview;
  }

  function comparisonBlock(scenario, event, configKey) {
    if (!compareEnabled || configKey === "baseline") return null;
    const selected = selectedTrace(event, configKey);
    const baseline = event.traces.baseline;
    const wrapper = element("div", "comparison");
    const selectedCard = element("section", "comparison-card");
    selectedCard.append(element("h4", "", data.evidence.labels[configKey]));
    selectedCard.append(element("p", "", selected.answer));
    selectedCard.append(element("p", "compare-stats", `${selected.providerCalls} provider call · ${selected.promptTokens} prompt tokens · ${selected.latencyMs} ms`));
    selectedCard.append(contextPreview(scenario, event, selected));
    const baselineCard = element("section", "comparison-card");
    baselineCard.append(element("h4", "", "Baseline"));
    baselineCard.append(element("p", "", baseline.answer));
    baselineCard.append(element("p", "compare-stats", `${baseline.providerCalls} provider call · ${baseline.promptTokens} prompt tokens · ${baseline.latencyMs} ms`));
    baselineCard.append(contextPreview(scenario, event, baseline));
    wrapper.append(selectedCard, baselineCard);
    return wrapper;
  }

  function evidenceBlock(scenario, configKey) {
    const section = element("section", "evidence-section");
    section.append(element("h3", "", "Source text and retained evidence"));
    section.append(element("p", "evidence-hint", "The badges show whether each displayed passage was selected in this recorded trace."));
    const list = element("div", "evidence-list");
    for (const passage of scenario.passages) {
      const event = scenario.events.find((item) => item.version === passage.version);
      const trace = event ? selectedTrace(event, configKey) : null;
      const retained = trace ? trace.selectedPassageIds.includes(passage.id) : false;
      const card = element("article", `evidence-card${retained ? " retained" : ""}`);
      const meta = element("div", "evidence-meta");
      meta.append(element("span", "evidence-id", `${passage.version} · ${passage.id}`));
      meta.append(element("span", "evidence-state", retained ? "RETAINED" : "NOT SELECTED"));
      card.append(meta, element("p", "", passage.text));
      list.append(card);
    }
    section.append(list);
    return section;
  }

  function render() {
    const scenario = data.scenarios.find((item) => item.id === scenarioSelect.value) || data.scenarios[0];
    const configKey = configurationSelect.value;
    output.replaceChildren();
    const intro = element("div", "scenario-intro");
    const copy = element("div");
    copy.append(element("h3", "", scenario.title), element("p", "", scenario.summary));
    intro.append(copy, element("span", "mode-chip", `${data.evidence.labels[configKey]} · saved data`));
    output.append(intro);

    for (const event of scenario.events) {
      const trace = selectedTrace(event, configKey);
      const grid = element("div", "event-grid");
      grid.append(traceCard(event, trace, configKey, scenario.events.length > 1 ? 0 : undefined), metricsCard(trace));
      output.append(grid);
      const comparison = comparisonBlock(scenario, event, configKey);
      if (comparison) output.append(comparison);
    }

    output.append(evidenceBlock(scenario, configKey));
    output.append(element("aside", "trace-callout", scenario.callout));
    output.append(element("p", "trace-id", `Workload: ${scenario.workload.replaceAll("_", " ")} · Evidence event${scenario.events.length > 1 ? "s" : ""}: ${scenario.events.map((event) => event.traces[configKey].eventId).join("; ")}`));
  }

  if (!data || !Array.isArray(data.scenarios)) {
    output.replaceChildren(element("p", "trace-callout", "Saved replay data could not be loaded. Check that demo/replay-data.js is present."));
    return;
  }

  for (const scenario of data.scenarios) {
    const option = document.createElement("option");
    option.value = scenario.id;
    option.textContent = scenario.title;
    scenarioSelect.append(option);
  }
  for (const configKey of data.evidence.configurations) {
    const option = document.createElement("option");
    option.value = configKey;
    option.textContent = data.evidence.labels[configKey];
    configurationSelect.append(option);
  }
  scenarioSelect.value = "exact-hit";
  configurationSelect.value = "exact_only";
  evidenceHash.textContent = data.evidence.sha256;
  scenarioSelect.addEventListener("change", render);
  configurationSelect.addEventListener("change", render);
  compareToggle.addEventListener("click", () => {
    compareEnabled = !compareEnabled;
    compareToggle.setAttribute("aria-pressed", String(compareEnabled));
    render();
  });
  render();
})();
