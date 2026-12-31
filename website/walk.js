const byId = id => document.getElementById(id);
const traces = JSON.parse(byId("traces").textContent);
const scenario = byId("scenario");
const icons = [
  "M3 4h18v13H9l-5 4v-4H3Z M7 9h10M7 13h6",
  "M5 2h10l4 4v16H5Z M14 2v5h5M9 11h6M9 15h6",
  "M4 5Q12 0 20 5v14Q12 24 4 19Z M4 5Q12 10 20 5M4 12Q12 17 20 12",
  "M12 2 3 6v5q0 7 9 11 9-4 9-11V6Z M8 12l3 3 5-6",
  "M4 12l5 5L20 6",
];
const labels = ["Request", "Prompt", "Exact match", "Check reuse", "Answer"];
const steps = labels.map((label, i) => {
  const button = document.createElement("button");
  button.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[i]}"/></svg>${label}`;
  button.addEventListener("click", () => move(i));
  byId("path").append(button);
  return button;
});

function describe(row) {
  const exact = row.reason === "exact_hit";
  const reuse = row.provider_calls === 0;
  const compressed = row.compressed;
  const prompt = compressed
    ? "AETHER ranks passages by keywords and meaning, penalizes duplicates and keeps linked exceptions together. It restores source order and recounts the full prompt, including instructions and the question."
    : "All passages fit. AETHER keeps the original order and counts the question, instructions and chat template with the model’s tokenizer. Compression is off for this request.";
  const scope = row.scenario === "different user scope"
    ? "A different user asks the same question. The earlier user’s entry is outside this scope."
    : row.corpus_version === "v2"
      ? "Version 2 of the Cedar handbook changes how long students can reserve a graphics processor (GPU). AETHER only considers saved answers from the selected version."
      : "The server resolves the user and tenant from credentials, validates the request and selects a document version.";
  const check = {
    exact_hit: ["Skip semantic search", "The exact key already matched. AETHER checks the source, cache generation and expiry again before returning the saved answer.", "Exact match"],
    exact_miss: ["Use exact matches only", "This request uses exact mode. AETHER cannot substitute a similar question, so it needs a fresh answer.", "Exact mode"],
    verified_miss: ["No verified answer yet", "This is the first request. There is no earlier answer to verify. AETHER needs to call the model.", "Empty cache"],
    verified_hit: ["Verify the paraphrase", "Similarity suggests the earlier question. AETHER checks protected facts and tests whether each question implies the other. Both directions passed here. The replay never becomes a new candidate.", "Paraphrase accepted"],
    protected_fact_mismatch: ["Reject a similar question", "The earlier answer covers ordinary users. Accessible sessions have a different rule. The protected role changed, so the verifier rejects reuse even though the wording is similar.", "Role changed"],
  }[row.reason];
  const verification = [["Decision", check[2]], ["Reason", row.reason]];
  if (["verified_hit", "protected_fact_mismatch"].includes(row.reason)) {
    verification.unshift(["Earlier question", traces["first question"].question]);
  }
  const context = [["Passages", row.passages], ["Prompt tokens", row.tokens], ["Prompt budget", row.budget]];
  if (compressed) context.unshift(["Before compression", traces["long documentation without compression"].tokens + " tokens"]);
  return [
    ["Identify the request", scope + " Only the server can set the cache scope.", "Request settings",
      [["Handbook", "Cedar · " + row.corpus_version], ["Cache mode", row.cache_mode], ["Compression", compressed ? "On" : "Off"]]],
    [compressed ? "Select the evidence" : "Prepare the full prompt", prompt, "Prepared context", context],
    [exact ? "Find an exact match" : "Check for an exact match",
      "AETHER checks the full question, instructions, source content, user scope, model, tokenizer and settings. " +
      (exact ? "The stored answer matches and is still valid." : "No current entry matches this request."),
      "Cache lookup", [["Exact key", exact ? "Hit" : "Miss"], ["Next", exact ? "Freshness check" : row.cache_mode === "verified" ? "Candidate search" : "Skip verification"]]],
    [check[0], check[1], "Reuse decision", verification],
    [reuse ? "Return the saved answer" : "Generate a fresh answer",
      reuse ? "AETHER rechecks the source, generation and expiry before replay. The prompt was prepared locally, but no tokens were sent to the model."
        : "One request leads the model call. Identical requests can share that work. AETHER only caches a complete answer if the source and generation are still current and the deadline holds.",
      "Recorded answer", [["Answer", row.answer], ["Model calls", row.provider_calls], ["Prompt tokens sent", row.upstream_prompt_tokens], ["Request time", row.elapsed_ms + " ms"]]],
  ];
}

let current = 0;
let timer;
function render() {
  const row = traces[scenario.value];
  const [title, explain, panel, fields] = describe(row)[current];
  byId("question").textContent = row.question;
  byId("progress").textContent = "Step " + (current + 1) + " of " + steps.length;
  byId("title").textContent = title;
  byId("explain").textContent = explain;
  byId("panel").textContent = panel;
  byId("values").replaceChildren(...fields.flatMap(([label, value]) => {
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = value;
    return [dt, dd];
  }));
  steps.forEach((step, i) => {
    step.setAttribute("aria-current", i === current ? "step" : "false");
    step.classList.toggle("done", i < current);
  });
  byId("prev").disabled = current === 0;
  byId("next").textContent = current === steps.length - 1 ? "Restart ↺" : "Next step →";
  byId("play").textContent = timer ? "Ⅱ Pause" : "▶ Play steps";
}

function stop() {
  clearInterval(timer);
  timer = undefined;
}
function move(index) {
  stop();
  current = index;
  render();
}
scenario.onchange = () => move(0);
byId("prev").onclick = () => move(current - 1);
byId("next").onclick = () => move((current + 1) % steps.length);
byId("play").onclick = () => {
  if (timer) return move(current);
  if (current === steps.length - 1) current = 0;
  timer = setInterval(() => {
    current++;
    if (current === steps.length - 1) stop();
    render();
  }, 6500);
  render();
};
document.addEventListener("visibilitychange", () => {
  if (document.hidden && timer) move(current);
});
render();
