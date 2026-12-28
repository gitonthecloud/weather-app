const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const { JSDOM } = require('jsdom');

const API_DIR = path.join(__dirname, '..', '..', 'src', 'api');
const read = relativePath => fs.readFileSync(path.join(API_DIR, relativePath), 'utf8');

const MELBOURNE = {
  city: 'Melbourne',
  observed_at: '2026-12-02T03:15',
  temperature_c: 21.4,
  humidity_pct: 55,
  wind_kmh: 12.3,
};

function latest(...cities) {
  return { readings: cities.map(city => ({ ...MELBOURNE, city })) };
}

// n readings, 15 minutes apart, starting at 03:00 UTC and rising 0.5 degrees each time.
function history(n) {
  const start = Date.parse('2026-12-02T03:00Z');
  return {
    city: 'Melbourne',
    readings: Array.from({ length: n }, (_, i) => ({
      ...MELBOURNE,
      observed_at: new Date(start + i * 15 * 60000).toISOString().slice(0, 16),
      temperature_c: 20 + i * 0.5,
    })),
  };
}

const ok = body => ({ ok: true, status: 200, json: async () => body });
const failure = () => ({ ok: false, status: 500, json: async () => ({}) });
const settle = () => new Promise(resolve => setTimeout(resolve, 20));

// This is a closure function: outer function normalResponses accepts an argument n and returns
// an inner function that accepts argument url.
const normalResponses = n => url => ok(url === '/api/latest' ? latest('Melbourne') : history(n));

// Loads the real dashboard.html, axes.js and app.js into a fake browser.
// fetch() is stubbed, and Chart.js is replaced by a fake that records
// how app.js configures it. (jsdom cannot draw on a canvas, and these
// tests are about our code, not about Chart.js itself.)
async function openDashboard(respond) {
  const dom = new JSDOM(read('dashboard.html'), { runScripts: 'outside-only', pretendToBeVisual: true });
  const { window } = dom;
  const charts = [];
  const schemeListeners = [];

  window.Chart = class {
    constructor(canvas, config) {
      this.canvas = canvas;
      this.config = config;
      this.destroyed = false;
      charts.push(this);
    }
 
    destroy() {
      this.destroyed = true;
    }
  };

  // Replaces browser's matchMedia with a stub function that
  // a. takes no argument
  // b. returns a single Javascript object with one method, addEventListener which just
  //    collects the functions it was given into the schemeListeners array.
  // c. when dashboard.html is loaded, it calls app.js which in turn calls a 'change'
  //    event listener for color-scheme handler. This is the function that ends up in
  //    the schemeListeners array.
  window.matchMedia = () => ({ addEventListener: (type, listener) => schemeListeners.push(listener) });
  
  window.fetch = async url => respond(url);
 
  window.eval(read('static/axes.js'));
  window.eval(read('static/app.js'));
  await settle();
  return { win: window, doc: window.document, charts, schemeListeners };
}

test('page loads Chart.js, then the helpers, then the app script, in that order', () => {
  const html = read('dashboard.html');
  const order = ['/static/chart.umd.js', '/static/axes.js', '/static/app.js'].map(src => html.indexOf(src));
  assert.ok(order.every(i => i >= 0), 'all three scripts are referenced');
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
});

test('renders a card per city and a chart with one dot per reading', async () => {
  const { doc, charts } = await openDashboard(normalResponses(8));

  assert.equal(doc.querySelectorAll('.card').length, 1);
  assert.match(doc.querySelector('.temp').textContent, /21\.4 °C/);
 
  assert.equal(charts.length, 1);
  const { config, canvas } = charts[0];
  assert.equal(config.type, 'line');
  assert.equal(canvas.id, 'chart');
 
  const data = config.data.datasets[0].data;
  assert.equal(data.length, 8);
  assert.equal(data[0].x, Date.parse('2026-12-02T03:00Z'));
  assert.equal(data[0].y, 20);
  assert.equal(data[7].x, Date.parse('2026-12-02T04:45Z'));
  assert.equal(data[7].y, 23.5);
});

test('draws both axes and their titles', async () => {
  const { charts } = await openDashboard(normalResponses(8));
  const { scales, plugins } = charts[0].config.options;
 
  assert.equal(scales.x.title.text, 'Time (UTC)');
  assert.equal(scales.y.title.text, 'Temperature (°C)');
  assert.equal(plugins.legend.display, false);
});

test('tooltips show the temperature and the UTC time', async () => {
  const { charts } = await openDashboard(normalResponses(4));
  const { callbacks } = charts[0].config.options.plugins.tooltip;
 
  assert.equal(callbacks.title([{ parsed: { x: Date.parse('2026-12-02T03:00Z') } }]), '03:00 UTC');
  assert.equal(callbacks.label({ parsed: { y: 20 } }), '20.0 °C');
  assert.equal(callbacks.label({ parsed: { y: 21.456 } }), '21.5 °C');
});

test('the time axis spans the data and ticks fall on round UTC half hours', async () => {
  const { charts } = await openDashboard(normalResponses(8));
  const x = charts[0].config.options.scales.x;
 
  assert.equal(x.min, Date.parse('2026-12-02T03:00Z'));
  assert.equal(x.max, Date.parse('2026-12-02T04:45Z'));
 
  const scale = { ticks: [] };
  x.afterBuildTicks(scale);
  const labels = Array.from(scale.ticks, tick => x.ticks.callback(tick.value));
  assert.deepEqual(labels, ['03:00', '03:30', '04:00', '04:30']);
});


test('changing the city destroys the old chart and builds a new one', async () => {
  const urls = [];
  const { win, doc, charts } = await openDashboard(url => {
    urls.push(url);
    return ok(url === '/api/latest' ? latest('Melbourne', 'Sydney') : history(4));
  });
 
  const select = doc.getElementById('city');
  select.value = 'Sydney';
  select.dispatchEvent(new win.Event('change'));
  await settle();
 
  assert.ok(urls.includes('/api/history?city=Melbourne'));
  assert.ok(urls.includes('/api/history?city=Sydney'));
  assert.equal(charts.length, 2);
  assert.equal(charts[0].destroyed, true);
  assert.equal(charts[1].destroyed, false);
});


test('rebuilds the chart when the visitor switches between light and dark mode', async () => {
  const { charts, schemeListeners } = await openDashboard(normalResponses(8));

  assert.equal(schemeListeners.length, 1);
  schemeListeners[0]();  // Calls the color-scheme handler
 
  assert.equal(charts.length, 2);
  assert.equal(charts[0].destroyed, true);
});


test('shows a message and draws no chart when there is not enough history', async () => {
  const { doc, charts } = await openDashboard(normalResponses(1));
 
  assert.equal(doc.getElementById('range').textContent, 'Not enough data yet.');
  assert.equal(charts.length, 0);
});


test('shows a message when there is no data at all', async () => {
  const { doc, charts } = await openDashboard(() => ok({ readings: [] }));
 
  assert.match(doc.getElementById('cards').textContent, /No data yet/);
  assert.equal(charts.length, 0);
});


test('shows an error message when the API fails', async () => {
  const { doc } = await openDashboard(() => failure());
 
  assert.match(doc.getElementById('cards').textContent, /Could not load data/);
});

