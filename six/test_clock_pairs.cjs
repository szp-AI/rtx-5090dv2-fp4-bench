'use strict';
const assert = require('node:assert/strict');
const {field, supplement} = require('./clock_pairs.cjs');
const sample = ns => ({rc: [0,0,0,0], types: [3,3,4,4], us: [0,1000,2000,3000], ns});
const good = 'within_pair_bounds', bad = 'inconsistent';

// Independent integer scan. A prior high of (reference - count) may drop
// by at most one tolerance, no matter how far back it occurred.
function scan(x) {
  let high = 0;
  for (let i = 1; i < 4; ++i) {
    if (x.us[i] < x.us[i-1] || x.ns[i] < x.ns[i-1]) return bad;
    const left = x.us[i] * 1000 - x.ns[i];
    if (high - left > 1000000) return bad;
    high = Math.max(high, left);
  }
  return good;
}
function counterexample(ns, missing) {
  const x = sample(ns), violations = [];
  for (let i = 0; i < 3; i++) for (let j = i + 1; j < 4; j++) {
    if (ns[j] - ns[i] > (j - i + 1) * 1000000) violations.push([i,j]);
  }
  assert.deepEqual(violations, [missing]);
  assert.equal(field(x), bad);
  assert.equal(scan(x), bad);
  return x;
}
const crossing = counterexample([0,1000001,3000001,3000001], [0,2]);
counterexample([0,0,2000000,3000001], [1,3]);
counterexample([0,2000001,2000001,2000001], [0,1]);
counterexample([0,0,0,2000001], [2,3]);
assert.equal(field(sample([0,1000000,3000000,3000000])), good);
assert.equal(field(sample([0,0,0,0])), good);
assert.equal(field(sample([0,4,3,8])), bad);
assert.equal(field({...sample([0,0,0,0]), us:[0,2,1,3]}), bad);

let checked = 0, missed = 0, crossingOnly = 0;
const steps = [0,1,999999,1000000,1000001,1999999,2000000,2000001];
for (const i of steps) for (const j of steps) for (const k of steps) {
  const x = sample([0,i,i+j,i+j+k]);
  const result = field(x);
  assert.equal(result, scan(x));
  checked++;
  if (i+j+k <= 4000000 && j <= 2000000 && result === bad) {
    missed++;
    if (Math.max(i,j,k) <= 2000000) crossingOnly++;
  }
}
assert.deepEqual([checked, missed, crossingOnly], [512, 68, 26]);
const unavailable = {rc:[3,3,3,3], types:[null,null,null,null]};
assert.equal(field(unavailable), 'unavailable');
for (const ns of [[0,0,1], [1,1,1,1], [0,0,1,1.5], [0,0,0,2**53], [0,0,0,null]])
  assert.throws(() => field(sample(ns)));
assert.throws(() => field({...unavailable, us:[0,0,0,0]}));
assert.throws(() => field({...crossing, types:[3,4,2,3]}));
assert.throws(() => field({...crossing, rc:[0,1,0,0]}));

// These fixtures isolate the supplemental predicate. No GPU replay or score.
const shell = {format:'dv2-contiguous-1', mode:'pilot', attempted_gpu:true,
  complete:true, shots_saved:16, clock_events:{version:'clock-field-bracket/1',
    values:{sw_power:crossing, sw_thermal:unavailable}}};
assert.deepEqual(supplement(shell),
  {pair_bounds_only:true, qualification:null, sw_power:bad, sw_thermal:'unavailable'});
for (const change of [{complete:false},{attempted_gpu:false},{exception_type:'test'},
  {synthetic:true},{mode:'host'},{unreadable:[]},{shots_saved:17},{clock_events:{}}])
  assert.throws(() => supplement({...shell,...change}));
console.log({checked, missed, crossingOnly});
