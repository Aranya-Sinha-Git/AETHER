const installGuide = document.querySelector("#install-guide");
const installSteps = [...installGuide.querySelectorAll(".install-step")];
const installOS = document.querySelector("#install-os");
const installProgress = document.querySelector("#install-progress");
const installPrev = document.querySelector("#install-prev");
const installNext = document.querySelector("#install-next");
const installCopy = document.querySelector("#install-copy");
const installCopyStatus = document.querySelector("#install-copy-status");
let installIndex = 0;
function showInstallStep() {
  installSteps.forEach((step, index) => { step.hidden = index !== installIndex; });
  installGuide.querySelectorAll("[data-os]").forEach(block => { block.hidden = block.dataset.os !== installOS.value; });
  installProgress.textContent = `Step ${installIndex + 1} of ${installSteps.length}`;
  installPrev.disabled = installIndex === 0;
  installNext.disabled = installIndex === installSteps.length - 1;
  installCopy.hidden = !installSteps[installIndex].querySelector(`[data-os="${installOS.value}"] code`);
  installCopyStatus.textContent = "";
}
installGuide.querySelector(".install-platform").hidden = false;
installGuide.querySelector(".install-actions").hidden = false;
installOS.addEventListener("change", showInstallStep);
installPrev.addEventListener("click", () => { installIndex--; showInstallStep(); });
installNext.addEventListener("click", () => { installIndex++; showInstallStep(); });
installCopy.addEventListener("click", async () => {
  const code = installSteps[installIndex].querySelector(`[data-os="${installOS.value}"] code`);
  try {
    await navigator.clipboard.writeText(code.textContent);
    installCopyStatus.textContent = "Command copied.";
  } catch {
    const range = document.createRange();
    range.selectNodeContents(code);
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    installCopyStatus.textContent = "Command selected; copy it manually.";
  }
});
showInstallStep();

// Keep bookmarks to the sections that used to live on this page working.
const demoSections = new Set(["#request-preview", "#walkthrough", "#compression", "#demo", "#results"]);
function followDemoBookmark() {
  if (demoSections.has(location.hash)) location.replace(`demo.html${location.hash}`);
}
window.addEventListener("hashchange", followDemoBookmark);
followDemoBookmark();
