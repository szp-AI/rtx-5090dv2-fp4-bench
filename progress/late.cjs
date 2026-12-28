'use strict';

// node late.cjs RELEASE
// Maxima are independent. A whole segment is guaranteed work; a positive
// overlap merely permits it. All paths share the same device-time window.
const assert = require('node:assert/strict');
const {traces} = require('./sync.cjs');
const TICK_NS = 32;

function maxima(paths, end, length) {
  // In ticks, all changes occur at integers. Every intervening open cell
  // has a half-tick representative, and the half-time boundary is on this
  // doubled grid too. Thus the finite scan covers every real left endpoint.
  const first = end, last = 2 * (end - length);
  assert(first <= last && last - first < 2 ** 24);
  const whole = new Int32Array(last - first + 2);
  const touch = new Int32Array(whole.length);
  function add(diff, a, b) {
    const l = Math.max(first, a), r = Math.min(last, b);
    if (l <= r) {
      ++diff[l - first];
      --diff[r - first + 1];
    }
  }
  for (const row of paths) {
    for (let j = 1; j < row.length; ++j) {
      const s = row[j - 1], e = row[j];
      // Segment [s,e] is contained iff e-L <= t <= s.
      add(whole, 2 * (e - length), 2 * s);
      // Intersection has positive length iff s-L < t < e.
      add(touch, 2 * (s - length) + 1, 2 * e - 1);
    }
  }
  let n = 0, m = 0, lo = 0, hi = 0;
  for (let j = 0; j < whole.length; ++j) {
    n += whole[j];
    m += touch[j];
    assert(0 <= n && n <= m);
    lo = Math.max(lo, n);
    hi = Math.max(hi, m);
  }
  assert(n === 0 && m === 0);
  return [lo, hi];
}

function selfTest() {
  // A single-tick slide can straddle two segments only at a noninteger t.
  const one = [[0, 1, 2, 3, 4]];
  assert.deepEqual(maxima(one, 4, 1), [1, 2]);
  assert.deepEqual(maxima(one, 4, 2), [2, 2]);
  // Direct intersection lengths on a finer grid. Include unequal path
  // endpoints, odd durations, and every subdivision of the longest path.
  for (let end = 4; end <= 8; ++end) {
    for (let mask = 0; mask < 2 ** (end - 1); ++mask) {
      const row = [0];
      for (let j = 1; j < end; ++j) if (mask & (1 << (j - 1))) row.push(j);
      row.push(end);
      const paths = [row, [1, end - 2, end - 1], [end - 1, end]];
      for (let length = 1; length * 2 <= end; ++length) {
        let lo = 0, hi = 0;
        for (let t = end / 2; t <= end - length; t += 0.25) {
          let a = 0, b = 0;
          for (const p of paths) for (let i = 1; i < p.length; ++i) {
            const span = Math.min(t + length, p[i]) - Math.max(t, p[i - 1]);
            a += span === p[i] - p[i - 1];
            b += span > 0;
          }
          lo = Math.max(lo, a);
          hi = Math.max(hi, b);
        }
        assert.deepEqual(maxima(paths, end, length), [lo, hi]);
      }
    }
  }
}

function report(root) {
  const out = [];
  for (const [id, rows] of traces(root)) {
    assert.equal(rows.length, id[0] === 'block' ? 170 : 1360);
    const paths = rows.map(row => {
      assert.equal(row.length, 129);
      return row.map((t, i) => {
        assert(Number.isSafeInteger(t / TICK_NS) && (i ? row[i - 1] < t : t >= 0));
        return t / TICK_NS;
      });
    });
    assert.equal(Math.min(...paths.map(p => p[0])), 0);
    const end = Math.max(...paths.map(p => p.at(-1)));
    const counts = [500000, 1000000].map(ns => maxima(paths, end, ns / TICK_NS));
    out.push({case: id, dur_ns: end * TICK_NS, counts});
  }
  assert.equal(out.length, 17);
  return out;
}

if (process.argv.length !== 3) throw Error('usage: node late.cjs RELEASE');
selfTest();
console.log(JSON.stringify(report(process.argv[2])));
