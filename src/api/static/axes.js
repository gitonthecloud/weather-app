// Pure helper functions for the chart axes. They do not use DOM, so they are extracted out
// into this so that they can be unit tested with Node.

const HOUR = 3600000;

// Round the axis range outwards to "nice" numbers (1, 2, 5 times a power of ten).
// This prevents line from touching the edges.
function niceTicks(min, max, count = 5) {
  const span = (max - min) || 1;
  const rawStep = span / (count - 1);
  const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const norm = rawStep / magnitude;
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * magnitude;
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;
  const ticks = [];
  for (let v = lo; v <= hi + step / 2; v += step) {
    ticks.push(Number(v.toFixed(10)));
  }
  return { lo, hi, ticks };
}


// Generate tick times on round UTC hours, with at most about six ticks across the range.
function timeTicks(t0, t1) {
  const steps = [0.5, 1, 2, 3, 4, 6, 12, 24].map(h => h * HOUR);
  const step = steps.find(s => (t1 - t0) / s <= 6) || 24 * HOUR;
  const ticks = [];
  for (let t = Math.ceil(t0 / step) * step; t <= t1; t += step) {
    ticks.push(t);
  }
  return ticks;
}


// Convert milliseconds to hh:mm UTC format
function hhmm(ms) {
  const d = new Date(ms);
  return String(d.getUTCHours()).padStart(2, '0') + ':' + String(d.getUTCMinutes()).padStart(2, '0');
}


// Lets Node (the unit tests) import these functions. Browsers skip this, because `module` is undefined there.
if (typeof module !== 'undefined' && module.exports) {
  module.exports = { niceTicks, timeTicks, hhmm };
}