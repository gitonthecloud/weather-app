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

// Loads the real dashboard.html, axes.js and app.js into a fake browser whose fetch() is stubbed.
async function openDashboard(respond) {
  const dom = new JSDOM(read('dashboard.html'), { runScripts: 'outside-only', pretendToBeVisual: true });
  const { window } = dom;
  window.fetch = async url => respond(url);
  window.eval(read('static/axes.js'));
  window.eval(read('static/app.js'));
  await settle();
  return window;
}

test('renders a card per city and a chart with one dot per reading', async () => {
  const win = await openDashboard(url => ok(url === '/api/latest' ? latest('Melbourne') : history(8)));
  const doc = win.document;

  assert.equal(doc.querySelectorAll('.card').length, 1);
  assert.match(doc.querySelector('.temp').textContent, /21\.4 °C/);
  assert.equal(doc.querySelectorAll('#chart circle').length, 8);
  assert.ok(doc.querySelector('#chart polyline').getAttribute('points'));
  assert.ok(doc.querySelectorAll('#chart .gridline').length >= 2);
  assert.ok(doc.querySelectorAll('#chart .tick').length >= 4);
});

test('draws both axes and their titles', async () => {
  const win = await openDashboard(url => ok(url === '/api/latest' ? latest('Melbourne') : history(8)));
  const doc = win.document;

  assert.equal(doc.querySelectorAll('#chart line.axis').length >= 2, true);
  const titles = [...doc.querySelectorAll('#chart .axis-title')].map(t => t.textContent);
  assert.deepEqual(titles, ['Time (UTC)', 'Temperature (°C)']);
});

test('each dot has a tooltip with the temperature and UTC time', async () => {
  const win = await openDashboard(url => ok(url === '/api/latest' ? latest('Melbourne') : history(4)));
  const tooltips = [...win.document.querySelectorAll('#chart circle title')].map(t => t.textContent);

  assert.equal(tooltips[0], '20.0 °C at 03:00 UTC');
  assert.equal(tooltips[3], '21.5 °C at 03:45 UTC');
});

test('draws the chart at the width of the page and redraws when it is resized', async () => {
  const win = await openDashboard(url => ok(url === '/api/latest' ? latest('Melbourne') : history(8)));
  const chart = win.document.getElementById('chart');

  // jsdom has no layout, so clientWidth is 0 and the minimum width of 320 is used.
  assert.equal(chart.getAttribute('viewBox'), '0 0 320 260');

  Object.defineProperty(chart, 'clientWidth', { value: 700, configurable: true });
  win.dispatchEvent(new win.Event('resize'));

  assert.equal(chart.getAttribute('viewBox'), '0 0 700 260');
  assert.equal(win.document.querySelectorAll('#chart circle').length, 8);
});

test('changing city results in request for that city\'s history', async () => {
  const urls = [];
  const win = await openDashboard(url => {
    urls.push(url);
    return ok(url === '/api/latest' ? latest('Melbourne', 'Sydney') : history(4));
  });

  const select = win.document.getElementById('city');
  select.value = 'Sydney';
  select.dispatchEvent(new win.Event('change'));
  await settle();

  assert.ok(urls.includes('/api/history?city=Melbourne'));
  assert.ok(urls.includes('/api/history?city=Sydney'));
});

test('shows a message when there is not enough history to draw', async () => {
  const win = await openDashboard(url => ok(url === '/api/latest' ? latest('Melbourne') : history(1)));

  assert.equal(win.document.getElementById('range').textContent, 'Not enough data yet.');
  assert.equal(win.document.querySelectorAll('#chart circle').length, 0);
});

test('shows a message when there is no data at all', async () => {
  const win = await openDashboard(() => ok({ readings: [] }));

  assert.match(win.document.getElementById('cards').textContent, /No data yet/);
});

test('shows an error message when the API fails', async () => {
  const win = await openDashboard(() => failure());

  assert.match(win.document.getElementById('cards').textContent, /Could not load data/);
});