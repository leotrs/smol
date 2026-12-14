// Shared helpers for the interactive figures. Each figure inlines this file, and several
// figures share one page, so the helpers are defined once on window and declared with var.
var SMW = window.SMW || (() => {
  const NS = "http://www.w3.org/2000/svg";
  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function fmt(x) { return Number(x).toLocaleString("en-US"); }
  function pct(x) {
    if (x === 0) return "0%";
    if (x >= 0.01) return (100 * x).toFixed(1) + "%";
    return (100 * x).toPrecision(2) + "%";
  }
  function num(x) {
    const r = Math.round(x * 1e4) / 1e4;
    return (Math.abs(r) < 5e-5 ? 0 : r).toString().replace("-", "−");
  }
  function linear(d0, d1, r0, r1) {
    const f = (v) => r0 + (v - d0) / (d1 - d0 || 1) * (r1 - r0);
    f.domain = [d0, d1];
    return f;
  }
  function ticks(lo, hi, count) {
    const span = hi - lo || 1;
    const raw = span / count;
    const p = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 5, 10].map((m) => m * p).find((s) => s >= raw);
    const out = [];
    for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) out.push(Math.round(t / step) * step);
    return out;
  }
  // A tooltip inside the figure's root element, placed next to the pointer.
  function tooltip(root) {
    const tip = document.createElement("div");
    tip.className = "smw-tip";
    root.appendChild(tip);
    return {
      show(evt, html) {
        tip.innerHTML = html;
        tip.style.display = "block";
        const r = root.getBoundingClientRect();
        let x = evt.clientX - r.left + 12, y = evt.clientY - r.top + 12;
        const w = tip.offsetWidth;
        if (x + w > r.width) x = evt.clientX - r.left - w - 12;
        tip.style.left = x + "px";
        tip.style.top = y + "px";
      },
      hide() { tip.style.display = "none"; },
    };
  }
  // Sequential ramp, light to dark, interpolated in log space between vmin and 1.
  const RAMP = ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
  function hex(c) { return [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)); }
  function rampColor(t) {
    t = Math.max(0, Math.min(1, t));
    const s = t * (RAMP.length - 1), i = Math.min(Math.floor(s), RAMP.length - 2), f = s - i;
    const a = hex(RAMP[i]), b = hex(RAMP[i + 1]);
    return "rgb(" + a.map((v, k) => Math.round(v + f * (b[k] - v))).join(",") + ")";
  }
  function logColor(v, vmin) {
    return rampColor((Math.log10(v) - Math.log10(vmin)) / (0 - Math.log10(vmin)));
  }
  return { el, fmt, pct, num, linear, ticks, tooltip, rampColor, logColor, RAMP };
})();
window.SMW = SMW;
