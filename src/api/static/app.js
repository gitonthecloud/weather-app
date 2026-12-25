const cards = document.getElementById('cards');
const citySelect = document.getElementById('city');
const chart = document.getElementById('chart');
const range = document.getElementById('range');

// helper function for creating a DOM element
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) { e.className = cls; }
  if (text !== undefined) { e.textContent = text; }
  return e;
}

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

// Get historical readings for the specified city and draw a temperature SVG line graph
async function loadHistory(city) {
  const data = await getJson('/api/history?city=' + encodeURIComponent(city));
  const pts = data.readings;
  chart.replaceChildren();
  if (pts.length < 2) { range.textContent = 'Not enough data yet.'; return; }
  const temps = pts.map(p => p.temperature_c);
  const min = Math.min(...temps), max = Math.max(...temps);
  const span = (max - min) || 1;
  const coords = temps.map((temp, idx) => {
    const x = 20 + (idx / (temps.length - 1)) * 560;
    const y = 200 - ((temp - min) / span) * 180;
    return x.toFixed(1) + ',' + y.toFixed(1);
  }).join(' ');

  // Draw the temperature line: an SVG <polyline> is a series of connected straight lines.
  const line = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
  line.setAttribute('points', coords);
  chart.append(line);
  range.textContent = city + ': ' + min.toFixed(1) + ' to ' + max.toFixed(1) + ' °C over the last ' + pts.length + ' readings';
}

// Update the temperature graph when different city is selected
citySelect.addEventListener('change', () => loadHistory(citySelect.value));

// Update reading cards when this script runs
loadLatest().catch(err => { cards.textContent = 'Could not load data: ' + err.message; });
