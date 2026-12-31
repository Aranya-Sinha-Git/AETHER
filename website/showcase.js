const showcase = JSON.parse(document.querySelector("#showcase-data").textContent);

{
  const preview = document.querySelector("#request-preview");
  const selector = preview.querySelector(".preview-selector");
  const output = preview.querySelector(".preview-data");
  const controls = [...selector.querySelectorAll("button")];
  const descriptions = {
    "first question": "There’s no saved answer yet. AETHER calls the model.",
    "identical question": "The same user asks the same question about the same handbook. AETHER returns the saved answer.",
    "protected role change": "Cedar’s handbook gives accessible sessions a longer timeout. AETHER calls the model for the answer to this different rule.",
    "changed corpus version": "A saved answer from version 1 could give the old limit. AETHER calls the model using version 2.",
  };

  function showRequest(key) {
    const row = showcase.traces[key];
    const cacheHit = row.provider_calls === 0;
    const question = output.querySelector("#hero-question");
    const change = output.querySelector("#hero-change");
    question.textContent = row.question;
    if (key === "protected role change") {
      const phrase = "accessible sessions";
      const index = row.question.indexOf(phrase);
      const highlight = document.createElement("mark");
      highlight.textContent = phrase;
      question.replaceChildren(row.question.slice(0, index), highlight, row.question.slice(index + phrase.length));
    }
    change.hidden = key !== "changed corpus version";
    if (!change.hidden) {
      const limits = showcase.handbook.studentGpuLimits;
      const current = document.createElement("mark");
      current.textContent = limits.v2;
      change.replaceChildren(
        `Cedar’s handbook used to let students book a graphics processor (GPU) for up to ${limits.v1}. `,
        "Version 2 raises that limit to ", current, ".",
      );
    }
    output.querySelector("#hero-route").textContent = cacheHit ? "Saved answer" : "Local model";
    output.querySelector("#hero-answer").textContent = row.answer;
    output.querySelector("#hero-reason").textContent = descriptions[key];
    output.querySelector("#hero-calls").textContent = row.provider_calls;
    output.querySelector("#hero-tokens").textContent = row.upstream_prompt_tokens;
    output.querySelector("#hero-version").textContent = row.corpus_version;
    controls.forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.request === key));
    });
    output.dataset.route = cacheHit ? "cache" : "model";
    // Restart the route transition for each selected recording, including two consecutive misses.
    const route = output.querySelector(".preview-route");
    route.classList.remove("route-enter");
    requestAnimationFrame(() => requestAnimationFrame(() => route.classList.add("route-enter")));
  }

  controls.forEach(button => button.addEventListener("click", () => showRequest(button.dataset.request)));
  showRequest("first question");
  output.hidden = false;
  selector.hidden = false;
}

{
  const grid = document.querySelector("#walk-grid");
  const frame = grid.querySelector(".walk-frame");
  const chapters = [...grid.querySelectorAll("[data-chapter]")];
  const controls = [...frame.querySelectorAll("[data-step]")];
  const exception = frame.querySelector("#walk-exception");
  const desktop = matchMedia("(min-width: 861px)");
  const chapterTrigger = () => window.innerHeight * .46;
  let step = 0;
  let framePending = false;

  function showStep(index, announce = false) {
    step = index;
    const useException = exception.getAttribute("aria-pressed") === "true";
    const row = showcase.traces[useException ? "protected role change" : "identical question"];
    const detail = [
      `AETHER identifies the user and selects version ${row.corpus_version.slice(1)} of the Cedar handbook.`,
      useException ? "AETHER sees that accessible sessions have a different timeout." : "AETHER finds a saved answer for the same question and handbook version.",
      `${row.answer} ${row.provider_calls === 0 ? "No model call." : "One model call."}`,
    ][step];
    frame.querySelector("#walk-question").textContent = row.question;
    frame.querySelector("#walk-detail").textContent = detail;
    frame.querySelectorAll("[data-path]").forEach(route => {
      const selected = step > 0 && route.dataset.path === (useException ? "model" : "cache");
      route.classList.toggle("is-route", selected);
    });
    controls.forEach((button, position) => {
      button.setAttribute("aria-current", position === step ? "step" : "false");
      chapters[position].classList.toggle("is-active", position === step);
    });
    if (announce) frame.querySelector("#walk-status").textContent = `${controls[step].textContent}. ${detail}`;
  }

  function syncScrollStep() {
    if (framePending || !desktop.matches) return;
    framePending = true;
    requestAnimationFrame(() => {
      framePending = false;
      const trigger = chapterTrigger();
      const next = chapters.findLastIndex(chapter => chapter.getBoundingClientRect().top <= trigger);
      if (next < 0 || next === step || grid.getBoundingClientRect().bottom < trigger) return;
      showStep(next);
    });
  }

  function jumpToStep(index) {
    showStep(index, true);
    if (desktop.matches) {
      // Place the chapter just inside the same threshold used for scroll-driven selection.
      window.scrollBy(0, chapters[index].getBoundingClientRect().top - chapterTrigger() + 8);
    }
  }

  controls.forEach((button, index) => button.addEventListener("click", () => jumpToStep(index)));
  exception.addEventListener("click", () => {
    const enabled = exception.getAttribute("aria-pressed") === "true";
    exception.setAttribute("aria-pressed", String(!enabled));
    jumpToStep(1);
  });
  window.addEventListener("scroll", syncScrollStep, { passive: true });
  desktop.addEventListener("change", syncScrollStep);
  showStep(0);
  grid.querySelector(".walk-sticky").hidden = false;
  grid.classList.add("walk-ready");
  syncScrollStep();
}

{
  const inspector = document.querySelector(".prompt-inspector");
  const list = inspector.querySelector("#prompt-passages");
  const buttons = [...inspector.querySelectorAll("[data-prompt]")];
  const prompts = {
    full: showcase.traces["long documentation without compression"],
    compressed: showcase.traces["same question with evidence compression"],
  };

  function showPrompt(mode) {
    const row = prompts[mode];
    const passages = mode === "full" ? showcase.passages : showcase.passages.filter(passage => passage.retained);
    inspector.querySelector("#prompt-question").textContent = row.question;
    inspector.querySelector("#prompt-answer").textContent = row.answer;
    inspector.querySelector("#prompt-tokens").textContent = row.tokens;
    inspector.querySelector("#prompt-count").textContent = ` · ${row.passages} passages`;
    list.replaceChildren(...passages.map(passage => {
      const item = document.createElement("li");
      const label = document.createElement("code");
      label.textContent = passage.id;
      item.append(label, document.createTextNode(passage.text));
      item.classList.toggle("retained-passage", passage.retained);
      if (passage.id === "v1.maintenance") {
        item.id = "maintenance-source";
        item.tabIndex = -1;
      }
      return item;
    }));
    list.scrollTop = 0;
    buttons.forEach(button => button.setAttribute("aria-pressed", String(button.dataset.prompt === mode)));
  }

  buttons.forEach(button => button.addEventListener("click", () => showPrompt(button.dataset.prompt)));
  inspector.querySelector("#prompt-source").addEventListener("click", () => {
    const source = list.querySelector("#maintenance-source");
    source.focus();
    source.scrollIntoView({ block: "nearest" });
  });
  showPrompt("full");
  inspector.hidden = false;
}

{
  const config = document.querySelector("#configuration-select");
  const compare = document.querySelector("#compare-toggle");
  config.addEventListener("change", () => {
    const baseline = config.value === "baseline";
    if (baseline && compare.getAttribute("aria-pressed") === "true") compare.click();
    compare.disabled = baseline;
  });
}
