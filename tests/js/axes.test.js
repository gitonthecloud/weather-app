const test = require('node:test');
const assert = require('node:assert/strict');

const { niceTicks, timeTicks, hhmm } = require('../../src/api/static/axes.js');

const HOUR = 3600000;

test('niceTicks rounds the range outwards to round numbers', () => {
  const { lo, hi, ticks } = niceTicks(13.2, 24.1);
  assert.equal(lo, 10);
  assert.equal(hi, 25);
  assert.deepEqual(ticks, [10, 15, 20, 25]);
});

test('niceTicks handles ranges that cross zero', () => {
  const { lo, hi, ticks } = niceTicks(-3.4, 2.2);
  assert.equal(lo, -4);
  assert.equal(hi, 4);
  assert.deepEqual(ticks, [-4, -2, 0, 2, 4]);
});

test('niceTicks copes with flat data (min equals max)', () => {
  const { lo, hi, ticks } = niceTicks(20, 20);
  assert.equal(lo, 20);
  assert.equal(hi, 20);
  assert.deepEqual(ticks, [20]);
});

test('niceTicks always covers the data and returns ascending ticks', () => {
  const ranges = [[0, 1], [12.3, 12.9], [-40, 50], [99.5, 101.5], [0.001, 0.004]];
  for (const [min, max] of ranges) {
    const { lo, hi, ticks } = niceTicks(min, max);
    assert.ok(lo <= min, `lo ${lo} should be <= ${min}`);
    assert.ok(hi >= max, `hi ${hi} should be >= ${max}`);
    assert.equal(ticks[0].toFixed(10), lo.toFixed(10));
    assert.equal(ticks[ticks.length - 1].toFixed(10), hi.toFixed(10));
    for (let i = 1; i < ticks.length; i++) {
      assert.ok(ticks[i] > ticks[i - 1]);
    }
  }
});

test('timeTicks places ticks on round four-hour marks across a 24 hour window', () => {
  const t0 = Date.parse('2026-12-02T03:00Z');
  const t1 = Date.parse('2026-12-03T03:00Z');
  const labels = timeTicks(t0, t1).map(hhmm);
  assert.deepEqual(labels, ['04:00', '08:00', '12:00', '16:00', '20:00', '00:00']);
});

test('timeTicks uses finer steps for short windows and stays within the range', () => {
  const t0 = Date.parse('2026-12-02T03:00Z');
  const t1 = Date.parse('2026-12-02T05:00Z');
  const ticks = timeTicks(t0, t1);
  assert.ok(ticks.length >= 3 && ticks.length <= 7);
  for (const t of ticks) {
    assert.ok(t >= t0 && t <= t1);
    assert.equal(t % (0.5 * HOUR), 0);
  }
});

test('timeTicks never returns more than seven ticks', () => {
  const t0 = Date.parse('2026-12-01T00:00Z');
  for (const hours of [1, 6, 24, 48, 72]) {
    assert.ok(timeTicks(t0, t0 + hours * HOUR).length <= 7, `${hours}h window`);
  }
});

test('hhmm formats UTC time with zero padding', () => {
  assert.equal(hhmm(Date.parse('2026-12-02T03:05Z')), '03:05');
  assert.equal(hhmm(Date.parse('2026-12-02T00:00Z')), '00:00');
  assert.equal(hhmm(Date.parse('2026-12-02T23:59Z')), '23:59');
});