// node warp_check.cjs RELEASE
// Conditional lower bounds on joint events, not a measured histogram.
// Assume W and R are integer sums over the same A active SM cycles, with
// 0 <= eligible <= active <= 48 on each cycle. No other pass or timer is used.
'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {createHash} = require('node:crypto');
const {gunzipSync} = require('node:zlib');

const digest = 'd815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c';
const metrics = [
  'sm__cycles_elapsed.sum', 'sm__cycles_active.sum', 'smsp__warps_active.sum',
  'sm__pipe_tensor_cycles_active.sum', 'sm__issue_active.sum', 'smsp__warps_eligible.sum'
];
const tags = [
  'q0', 'q5', 'q16', 'Or4x1s0O1', 'O16', 'Or16', 'O8r', 'O8c', 'O4',
  'O2', 'Q16', 'Q8', 'Q4', 'M16b4', 'M8w4', 'M8w8', 'M4b8'
];

function bounds(a, w, r) {
  const A = BigInt(a), W = BigInt(w), R = BigInt(r);
  assert(A > 0n && W <= 48n * A && W >= A && R >= 0n && R <= W);
  // Each cycle below h consumes at least 49-h units of missing active warps.
  const missing = 48n * A - W;
  return [25n, 33n, 41n, 45n].map(h => {
    const below = missing / (49n - h);
    return [0n, 1n, 2n, 3n, 48n].map(e => {
      // Each cycle above e uses at least e+1 eligible warps. None exceed 48.
      const above = e === 48n ? 0n : R / (e + 1n);
      const guaranteed = A - below - above;
      return guaranteed > 0n ? Number(guaranteed) : 0;
    });
  });
}

function check(release) {
  const bytes = readFileSync(join(release, 'r38', 'g1', 'wave01', 'waves.json.gz'));
  assert.equal(createHash('sha256').update(bytes).digest('hex'), digest);
  const doc = JSON.parse(gunzipSync(bytes).toString('utf8'));
  assert.equal(doc.complete, true);
  assert.equal(doc.scored, false);
  const range = doc.ranges.occupancy;
  assert.deepEqual(range.metrics, metrics);
  assert.equal(range.dropped, 0);
  assert.equal(range.passes, 1);
  assert.equal(range.manual, true);
  const rows = doc.rows.filter(row => row.phase === 'occupancy');
  for (const seq of [rows, range.planned, range.raw]) {
    assert(Array.isArray(seq) && seq.length === 34);
  }
  return range.raw.map(({name, counters}, index) => {
    const side = index < 17 ? 0 : 1;
    const tag = tags[side ? 33 - index : index];
    const layout = doc.images[tag].layout, row = rows[index];
    assert.equal(layout.tag, tag);
    const expected = ['x' + String(index).padStart(2, '0'), tag, layout.grid, layout.nt / 32].join('_');
    assert.equal(name, expected);
    assert.equal(range.planned[index], expected);
    assert.equal(row.tag, tag);
    assert.equal(row.side, side);
    assert.equal(row.count, 1);
    assert.equal(row.words, layout.words);
    assert.equal(row.errors, 0);
    assert.equal(row.canaries, true);
    assert(Array.isArray(counters) && counters.length === 6);
    const [E, A, W, P, I, R] = counters;
    assert([E, A, W, P, R].every(Number.isSafeInteger));
    // The recorded issue metric includes half-integers. Neither P nor I enters the bound.
    assert(Number.isFinite(I) && Number.isSafeInteger(2 * I) && I > 0 && P > 0 && E >= A);
    return {tag, side, E, A, W, R, lower: bounds(A, W, R)};
  });
}

try {
  assert.equal(process.argv.length, 3);
  console.log(JSON.stringify(check(process.argv[2])));
} catch {
  console.error('Expected the pinned R38 occupancy record. Usage: node warp_check.cjs RELEASE');
  process.exitCode = 1;
}
