// NOTE: This file can access functions defined in axes.js without explicitly importing it
// due to the script order specified in the dashboard page. When the number of Javascript
// files grow, consider switching to "module" mode.

const cards = document.getElementById('cards');
const citySelect = document.getElementById('city');
const canvas = document.getElementById('chart');
const range = document.getElementById('range');

// The Chart.js instance and the readings it shows. Use it to rebuild the chart
// when the visitor's colour scheme changes
let chart = null;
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

// Chart.js draws on a canvas, which CSS variables can't reach, so read the current colours here.
function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}


function destroyChart() {
  if (chart) {
    chart.destroy();
    chart = null;
  }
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
  destroyChart(); // clear chart for new draw

  const muted = cssVar('--muted');
  const line = cssVar('--line');
  const gridColor = 'rgba(128, 128, 128, 0.25)';
  const points = pts.map(p => ({ x: Date.parse(p.observed_at + 'Z'), y: p.temperature_c }));
  const t0 = points[0].x;
  const t1 = points[points.length - 1].x;
 
  chart = new Chart(canvas, {
    type: 'line',
    data: {
      datasets: [{
        label: 'Temperature (°C)',
        data: points,
        borderColor: line,
        backgroundColor: line,
        borderWidth: 2,
        pointRadius: 2.5,
        pointHoverRadius: 5,
        tension: 0,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: 'nearest', axis: 'x', intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            title: items => hhmm(items[0].parsed.x) + ' UTC',
            label: item => item.parsed.y.toFixed(1) + ' °C',
          },
        },
      },
      scales: {
        x: {
          type: 'linear',
          min: t0,
          max: t1,
          title: { display: true, text: 'Time (UTC)', color: muted },
          ticks: { color: muted, callback: value => hhmm(value) },
          grid: { color: gridColor },
          // Use round UTC hours for the x-axis tick marks instead of Chart.js's default numeric steps.
          afterBuildTicks: scale => { scale.ticks = timeTicks(t0, t1).map(value => ({ value })); },
        },
        y: {
          title: { display: true, text: 'Temperature (°C)', color: muted },
          ticks: { color: muted },
          grid: { color: gridColor },
        },
      },
    },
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

  if (pts.length < 2) {
    destroyChart();
    current = null;
    range.textContent = 'Not enough data yet.';
    return;
  }

  current = pts;
  drawChart(pts);
  const temps = pts.map(p => p.temperature_c);
  const min = Math.min(...temps), max = Math.max(...temps);  
  range.textContent = city + ': ' + min.toFixed(1) + ' to ' + max.toFixed(1) + ' °C over the last ' + pts.length + ' readings';
}


// Update the temperature graph when different city is selected
citySelect.addEventListener('change', () => loadHistory(citySelect.value));

// Rebuild the chart with the right colours if the visitor switches between light and dark mode.
if (window.matchMedia) {
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if (current) { drawChart(current); }
  });
}

// Update reading cards when this script runs
loadLatest().catch(err => { cards.textContent = 'Could not load data: ' + err.message; });
