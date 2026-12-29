'use strict';
// Independent prefix/suffix bound. Inputs are relative event durations only.
const fs = require('node:fs');
const assert = require('node:assert/strict');

function analyze([u, k, t]) {
  const n = u.length;
  assert(n >= 32 && n === k.length && n <= 172160);
  assert(Number.isSafeInteger(t) && t > 0);
  assert([...u, ...k].every(x => Number.isSafeInteger(x) && x > 0 && x < 1e9));
  const sum = x => x.reduce((v, e) => v+e, 0);
  let prefix = sum(u), suffix = 0, bound = 0;
  for (let j = n-1; j >= 0; --j) {
    suffix += k[j];
    bound = Math.max(bound, prefix+suffix);
    prefix -= u[j];
  }
  assert(bound <= t);
  // Each shift keeps the same prep indices. Split the differences only
  // after alignment, then use order statistics within each part.
  const widths = [[], [], []];
  for (let delta = -3; delta <= 3; ++delta) {
    const a = u.slice(4,-4).map((x,i) => x-k[4+i+delta]);
    const m = Math.floor(a.length/2);
    [a.slice(), a.slice(0,m), a.slice(m)].forEach((row, i) => {
      row.sort((x,y) => x-y);
      widths[i].push(row[Math.floor(row.length*0.9)]-row[Math.floor(row.length*0.1)]);
    });
  }
  return {shots:n, wall_ns:t, prep_ns:sum(u), kernel_ns:suffix,
    overlap_min_ns:Math.max(0, suffix-(t-sum(u))), two_stage_min_ns:bound,
    qualification:null, widths_ns:widths};
}
if (require.main === module)
  console.log(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8')).map(analyze)));
module.exports = {analyze};
