// Draw a trefoil from rings of ink dots, back to front for depth.
function drawKnot(canvas) {
  const { cos, sin, PI, hypot } = Math;
  const ctx = canvas.getContext("2d");
  const points = [];
  function curve(t) {
    const r = 2 + .83 * cos(3 * t);
    const angle = 2 * t - .76;
    const y = r * sin(angle);
    const z = 1.14 * sin(3 * t);
    return [r * cos(angle), .84 * y + .54 * z, .84 * z - .54 * y];
  }
  for (let i = 0; i < 580; i++) {
    const t = 2 * PI * i / 580;
    const center = curve(t);
    const tangent = curve(t + .001).map((n, k) => n - center[k]);
    const [x,y,z] = tangent.map(n => n / hypot(...tangent));
    const length = hypot(x,y);
    for (let j = 0; j < 68; j++) {
      const angle = 2 * PI * j / 68 + t;
      const a = cos(angle), b = sin(angle);
      const normal = [(-y*a - x*z*b)/length, (x*a - y*z*b)/length, length*b];
      const [u,v,w] = center.map((n,k) => n + .78 * normal[k]);
      points.push({u,v,w,light: normal[2] - .45 * normal[1]});
    }
  }
  const us = points.map(p => p.u), vs = points.map(p => p.v);
  const scale = Math.min(1330/(Math.max(...us)-Math.min(...us)), 1170/(Math.max(...vs)-Math.min(...vs)));
  const cx = (Math.max(...us)+Math.min(...us))/2, cy = (Math.max(...vs)+Math.min(...vs))/2;
  for (const {u,v,w,light} of points.sort((a,b) => a.w-b.w)) {
    ctx.fillStyle = 'hsla(' + (230-7*light) + ',98%,' + (49+12*light+3*w) + '%,.87)';
    ctx.beginPath();
    ctx.arc(700+(u-cx)*scale,620+(v-cy)*scale,2.85+.42*w-.65*light,0,2*PI);
    ctx.fill();
  }
}
drawKnot(document.querySelector("canvas"));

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

const config = document.querySelector("#configuration-select");
const compare = document.querySelector("#compare-toggle");
config.addEventListener("change", () => {
  const baseline = config.value === "baseline";
  if (baseline && compare.getAttribute("aria-pressed") === "true") compare.click();
  compare.disabled = baseline;
});
