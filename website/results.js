// T15 family counts, in baseline and compression-only order (docs/T15-EVALUATION.md).
const workloads = [
  { name: "Mostly unique", total: 20, exact: [7, 6], fact: [14, 13] },
  { name: "Paraphrase-heavy", total: 5, exact: [3, 1], fact: [5, 4] },
  { name: "Repeated exact", total: 5, exact: [5, 5], fact: [5, 5] },
  { name: "Skewed popularity", total: 2, exact: [2, 2], fact: [2, 2] },
  { name: "Changing version", total: 5, exact: [5, 5], fact: [5, 5] },
];

const measure = document.querySelector("#measure");
function renderQuality() {
  const metric = measure.value;
  const rows = workloads.map(workload => {
    const row = document.createElement("div");
    row.className = "workload";
    const name = document.createElement("span");
    name.textContent = workload.name;
    row.append(name);
    workload[metric].forEach((count, i) => {
      const track = document.createElement("div");
      const bar = document.createElement("div");
      bar.style.width = (100 * count / workload.total) + "%";
      track.append(bar);
      const value = document.createElement("span");
      value.textContent = count + "/" + workload.total;
      track.setAttribute("role", "img");
      track.setAttribute("aria-label", (i ? "Compression " : "Baseline ") + value.textContent);
      value.setAttribute("aria-hidden", "true");
      row.append(track, value);
    });
    return row;
  });
  document.querySelector("#workloads").replaceChildren(...rows);
  document.querySelector("#metric-note").textContent = (metric === "exact"
    ? "Answers must match the reference after text normalization."
    : "Answers must preserve the required facts, including negation.")
    + " Each rule family counts once per workload.";
}
measure.addEventListener("change", renderQuality);
renderQuality();

document.querySelector("#replay-case").addEventListener("click", () => {
  document.querySelector("#scenario-select").value = "compression-exception";
  const mode = document.querySelector("#configuration-select");
  mode.value = "compression_only";
  mode.dispatchEvent(new Event("change"));
  const toggle = document.querySelector("#compare-toggle");
  if (toggle.getAttribute("aria-pressed") === "false") toggle.click();
});
