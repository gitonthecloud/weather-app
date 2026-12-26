const cards = document.getElementById('cards');
const citySelect = document.getElementById('city');
const chart = document.getElementById('chart');
const range = document.getElementById('range');

const SVG_NS = 'http://www.w3.org/2000/svg';
const MARGIN = { top: 12, right: 16, bottom: 44, left: 56 };
const HEIGHT = 260;
const HOUR = 3600000;

// The data behind the chart currently on screen, kept so it can be redrawn when the window is resized.
let current = null;


// helper function for creating a DOM element
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) { e.className = cls; }
  if (text !== undefined) { e.textContent = text; }
  return e;
}


// [-------
// Chart functions

// function for creating SVG elements
// tag is the element name
// attrs is the element attributes in JSON format
// text is contents of the element
function svgEl(tag, attrs, text) {
  const e = document.createElementNS(SVG_NS, tag);
  for (const [name, value] of Object.entries(attrs || {})) {
    e.setAttribute(name, value);
  }
  if (text !== undefined) {
    e.textContent = text;
  }
  return e;
}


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
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Number(v.toFixed(10)));
  return { lo, hi, ticks };
}


// Generate tick times on round UTC hours, with at most about six ticks across the range.
function timeTicks(t0, t1) {
  const steps = [0.5, 1, 2, 3, 4, 6, 12, 24].map(h => h * HOUR);
  const step = steps.find(s => (t1 - t0) / s <= 6) || 24 * HOUR;
  const ticks = [];
  for (let t = Math.ceil(t0 / step) * step; t <= t1; t += step) ticks.push(t);
  return ticks;
}


// Convert milliseconds to hhmm format
function hhmm(ms) {
  const d = new Date(ms);
  return String(d.getUTCHours()).padStart(2, '0') + ':' + String(d.getUTCMinutes()).padStart(2, '0');
}

// Draw a chart for the given reading points which looks like:
// {
// "readings": [
//     {
//         "temperature_c": 16.0,
//         "humidity_pct": 68.0,
//         "city": "Melbourne",
//         "wind_kmh": 21.2,
//         "observed_at": "2026-12-24T07:30"
//     }, ...
// ]}
function drawChart(pts) {
  const width = Math.max(320, chart.clientWidth); /* clientWidth + svg CSS width = whole page */
  const plotW = width - MARGIN.left - MARGIN.right;
  const plotH = HEIGHT - MARGIN.top - MARGIN.bottom;
  const bottom = MARGIN.top + plotH;
 
  chart.setAttribute('viewBox', '0 0 ' + width + ' ' + HEIGHT);
  chart.replaceChildren();
 
  const times = pts.map(p => Date.parse(p.observed_at + 'Z'));
  const temps = pts.map(p => p.temperature_c);
  const t0 = times[0];
  const t1 = times[times.length - 1];
  const { lo, hi, ticks } = niceTicks(Math.min(...temps), Math.max(...temps));
 
  // Y axis:
  // scale: map a temperature to a pixel position inside the plot area.
  const y = v => bottom - ((v - lo) / ((hi - lo) || 1)) * plotH;
  // horizontal gridlines with temperature labels.
  ticks.forEach(v => {
    chart.append(
      svgEl('line', { x1: MARGIN.left, x2: width - MARGIN.right, y1: y(v), y2: y(v), class: 'gridline' }),
      svgEl('text', { x: MARGIN.left - 8, y: y(v) + 4, 'text-anchor': 'end', class: 'tick' }, String(v))
    );
  });
 
  // X axis: 
  // scale: map a time to a pixel position inside the plot area.
  const x = t => MARGIN.left + ((t - t0) / ((t1 - t0) || 1)) * plotW;
  // tick marks with UTC time labels. 
  timeTicks(t0, t1).forEach(t => {
    chart.append(
      svgEl('line', { x1: x(t), x2: x(t), y1: bottom, y2: bottom + 5, class: 'axis' }),
      svgEl('text', { x: x(t), y: bottom + 19, 'text-anchor': 'middle', class: 'tick' }, hhmm(t))
    );
  });
 
  // Axis lines and titles.
  chart.append(
    svgEl('line', { x1: MARGIN.left, x2: MARGIN.left, y1: MARGIN.top, y2: bottom, class: 'axis' }),
    svgEl('line', { x1: MARGIN.left, x2: width - MARGIN.right, y1: bottom, y2: bottom, class: 'axis' }),
    svgEl('text', { x: MARGIN.left + plotW / 2, y: HEIGHT - 6, 'text-anchor': 'middle', class: 'axis-title' }, 'Time (UTC)'),
    svgEl('text', {
      transform: 'translate(14,' + (MARGIN.top + plotH / 2) + ') rotate(-90)',
      'text-anchor': 'middle',
      class: 'axis-title',
    }, 'Temperature (°C)')
  );
 
  // Data: the temperature line, plus a dot per reading with a hover tooltip.
  // Hover tooltip is achieved by setting the title element; and relying on the built-in feature
  // of modern browser to display the description when a pointer rests on the element.
  const coords = pts.map((p, i) => x(times[i]).toFixed(1) + ',' + y(p.temperature_c).toFixed(1)).join(' ');
  chart.append(svgEl('polyline', { points: coords }));
  pts.forEach((p, i) => {
    const dot = svgEl('circle', { cx: x(times[i]), cy: y(p.temperature_c), r: 2.5, class: 'dot' });
    dot.append(svgEl('title', {}, p.temperature_c.toFixed(1) + ' °C at ' + hhmm(times[i]) + ' UTC'));
    chart.append(dot);
  });
}


// ]-------









// helper function for fetching data from URL
async function getJson(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(url + ' returned ' + r.status);
  return r.json();
}


// Get latest readings via API, attach them to the 'cards' element
async function loadLatest() {
  const data = await getJson('/api/latest');
  cards.replaceChildren();
  citySelect.replaceChildren();
  data.readings.forEach(r => {
    const c = el('div', 'card');
    c.append(
      el('h2', '', r.city),
      el('div', 'temp', r.temperature_c.toFixed(1) + ' °C'),
      el('div', 'muted', 'Humidity ' + r.humidity_pct + '% · Wind ' + r.wind_kmh + ' km/h'),
      el('div', 'muted', 'Observed ' + r.observed_at + ' UTC')
    );
    cards.append(c);
    const o = el('option', '', r.city);
    o.value = r.city;
    citySelect.append(o);
  });
  if (data.readings.length) {
    loadHistory(citySelect.value);
  }
  else {
    cards.textContent = 'No data yet. Check back after the next scheduled run.';
  }
}



// Get historical readings for the specified city and draw a plain temperature SVG line graph
async function loadHistory(city, withScale=true) {
  const data = await getJson('/api/history?city=' + encodeURIComponent(city));
  const pts = data.readings;
  chart.replaceChildren();
  if (pts.length < 2) {
    range.textContent = 'Not enough data yet.';
    return;
  }
  const temps = pts.map(p => p.temperature_c);
  const min = Math.min(...temps), max = Math.max(...temps);
  
  if (withScale) {
    current = pts;
    drawChart(pts);
  } else {  
    const span = (max - min) || 1;
    const coords = temps.map((temp, idx) => {
      const x = 20 + (idx / (temps.length - 1)) * 560;
      const y = 200 - ((temp - min) / span) * 180;
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');

    // Draw the temperature line: an SVG <polyline> is a series of connected straight lines.
    const line = document.createElementNS(SVG_NS, 'polyline');
    line.setAttribute('points', coords);
    chart.append(line);
  }

  range.textContent = city + ': ' + min.toFixed(1) + ' to ' + max.toFixed(1) + ' °C over the last ' + pts.length + ' readings';
}


// Update the temperature graph when different city is selected
citySelect.addEventListener('change', () => loadHistory(citySelect.value));

// When window is resized use the same readings to draw chart.
window.addEventListener('resize', () => { if (current) { drawChart(current); } });

// Update reading cards when this script runs
loadLatest().catch(err => { cards.textContent = 'Could not load data: ' + err.message; });
