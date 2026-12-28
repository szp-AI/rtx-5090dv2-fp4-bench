'use strict';
// node progress/budget.cjs RELEASE
// Historical cost scenarios for the proposed 288 launches. The two totals
// reuse past launch-to-sync spans, not end-to-end or new measurements.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {gunzipSync} = require('node:zlib');

function scenario(runs, kind) {
  const ops = kind === 'int8' ? 2920577761280 : 11682311045120;
  let min_ns = 0, max_ns = 0, slowest_ns = 0;
  for (const seed of [748731, 297208]) {
    const outputs = new Set();
    for (const p of [1, 2, 4, 8]) {
      const cell = runs.filter(r => r.kind === kind && r.seed === seed && r.requested === p);
      assert.deepEqual(cell.map(r => r.phase), ['small', 'forward', 'reverse', 'observed']);
      // The one-segment layout probe does not enter any of these numbers.
      const [forward, reverse, observed] = cell.slice(1).map(r => {
        assert.equal(r.ops, ops);
        assert.deepEqual([r.grid, r.nt, r.shared], [170*p, 256/p, 82944/p]);
        assert.deepEqual(r.placement, {moved:0, sms:170, coincident:170, eligible:true});
        assert(Number.isSafeInteger(r.wall_ns) && r.wall_ns > 0 && r.wall_ns < 150000000);
        outputs.add(r.output);
        return r.wall_ns;
      });
      // Each marker setting occurs eight times for scoring and once as a lead-in.
      min_ns += 9 * (observed + Math.min(forward, reverse));
      max_ns += 9 * (observed + Math.max(forward, reverse));
      slowest_ns = Math.max(slowest_ns, forward, reverse, observed);
    }
    assert.equal(outputs.size, 1);
  }
  return {kind, min_ns, max_ns, slowest_ns};
}

if (process.argv.length !== 3) throw Error('usage: node progress/budget.cjs RELEASE');
const raw = readFileSync(join(process.argv[2], 'r38', 'DV2-Frontier', 'partition01.json.gz'));
assert.equal(createHash('sha256').update(raw).digest('hex'),
  '85c5ca446c295c401d6139df69dad55f7d652fbdbf8d9bba4c3e58d4e852c60b');
const capture = JSON.parse(gunzipSync(raw).toString('utf8'));
assert.equal(capture.complete, true);
assert.equal(capture.runs.length, 64);
console.log(JSON.stringify(['int8', 'fp4'].map(kind => scenario(capture.runs, kind))));
