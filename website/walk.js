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
    ? "AETHER finds handbook passages that match the question by words and meaning, avoids duplicates, and keeps related exceptions together. It restores the document order and counts all the text sent to the model, including the question and instructions."
    : "All passages fit, so AETHER keeps them in document order. It counts the question, instructions and formatting sent to the model. Shortening the document is not needed for this request.";
  const scope = row.scenario === "different user scope"
    ? "A different user asks the same question. The earlier user’s entry is outside this scope."
    : row.corpus_version === "v2"
      ? "Version 2 of the Cedar handbook changes how long students can reserve a graphics processor (GPU). AETHER only considers saved answers from the selected version."
      : "The server identifies the user and organization from their sign-in, checks the request and selects a document version.";
  const check = {
    exact_hit: ["Use the exact saved answer", "The question and request settings match. Before returning the answer, AETHER checks that the handbook has not changed and the answer has not expired.", "Exact match"],
    exact_miss: ["Use exact matches only", "This request only reuses an answer to the same question with the same settings. A similar question needs a fresh answer.", "Exact match only"],
    verified_miss: ["No saved answer to check", "This is the first request. There is no earlier answer to compare, so AETHER asks the model for a fresh answer.", "No saved answer"],
    verified_hit: ["Check the rephrased question", "A search finds a similar earlier question. AETHER checks that important details, such as the user type, match and that both questions mean the same thing. If they do, it reuses the original saved answer.", "Same meaning"],
    protected_fact_mismatch: ["Get a fresh answer", "The earlier answer is for ordinary users, but this question is about accessible sessions, which have a different timeout. AETHER asks the model for a fresh answer instead of reusing the ordinary-user answer.", "Different user type"],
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
      "AETHER checks that the question, instructions, handbook, user, model and settings match the saved request. " +
      (exact ? "The saved answer matches and is still valid." : "There is no saved answer for this exact request."),
      "Saved-answer lookup", [["Exact match", exact ? "Found" : "Not found"], ["Next", exact ? "Check it is current" : row.cache_mode === "verified" ? "Search for similar questions" : "No further check"]]],
    [check[0], check[1], "Reuse decision", verification],
    [reuse ? "Return the saved answer" : "Generate a fresh answer",
      reuse ? "Before reusing the saved answer, AETHER checks that the handbook has not changed and the answer has not expired. No text was sent to the model for this request."
        : "AETHER asks the model for a fresh answer. Identical requests can share that work. It saves a complete answer only if the handbook has not changed while the model was working.",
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
