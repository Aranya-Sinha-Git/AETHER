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

const copy = document.querySelector("#copy");
copy.addEventListener("click", async () => {
  const code = document.querySelector("pre code");
  try {
    await navigator.clipboard.writeText(code.textContent);
    copy.textContent = "Copied";
  } catch {
    const range = document.createRange();
    range.selectNodeContents(code);
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    copy.textContent = "Selected for manual copy";
  }
});

const config = document.querySelector("#configuration-select");
const compare = document.querySelector("#compare-toggle");
config.addEventListener("change", () => {
  const baseline = config.value === "baseline";
  if (baseline && compare.getAttribute("aria-pressed") === "true") compare.click();
  compare.disabled = baseline;
});
