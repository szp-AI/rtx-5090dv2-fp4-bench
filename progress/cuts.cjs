'use strict';
// node cuts.cjs RELEASE [SYNC_DIR]
// Fixed-trace arithmetic on the public FP4 marker matrices. Prefixes stop
// at each path's kth marker. Sums of group envelopes retain all 128 segments.
// Neither calculation predicts a new execution with barriers or restarts.
const assert = require('node:assert/strict');
const {resolve} = require('node:path');

const N = 128;
const work = 1360n * 2048n * 32768n;
const budget = k => Number(BigInt(k) * work / 3352000n);

function analyze(id, rows) {
  const first = Array(N+1).fill(Infinity);
  const last = Array(N+1).fill(-Infinity);
  for (const row of rows) {
    assert.equal(row.length, N+1);
    for (let k = 0; k <= N; ++k) {
      const t = row[k];
      assert(Number.isSafeInteger(t) && (k ? t > row[k-1] : t >= 0));
      first[k] = Math.min(first[k], t);
      last[k] = Math.max(last[k], t);
    }
  }
  // cut_ns includes both endpoints for reference. Only interior cuts are
  // charged. All other vectors are indexed from k=1 or W=1, respectively.
  const cut_ns = last.map((t,k) => t-first[k]);
  const elapsed_ns = last.slice(1).map(t => t-first[0]);
  const slack_ns = elapsed_ns.map((t,i) => budget(i+1)-t);
  let argmax = 1, fastestThroughputK = 1, longestPassingK = 0;
  const sync_ns = [];
  for (let k = 1; k <= N; ++k) {
    if (slack_ns[k-1] > slack_ns[argmax-1]) argmax = k;
    if (BigInt(k)*BigInt(elapsed_ns[fastestThroughputK-1]) >
        BigInt(fastestThroughputK)*BigInt(elapsed_ns[k-1])) fastestThroughputK = k;
    if (slack_ns[k-1] >= 0) longestPassingK = k;

    let total = 0, expanded = elapsed_ns[N-1];
    for (let start = 0; start < N; start += k) {
      const stop = Math.min(start+k, N);
      total += last[stop] - first[start];
      if (start) expanded += cut_ns[start];
    }
    assert(Number.isSafeInteger(total) && total === expanded);
    sync_ns.push(total);
  }
  return {case:id, paths:rows.length, maxSlack:slack_ns[argmax-1], argmax,
          fastestThroughputK, longestPassingK, elapsed_ns, slack_ns, cut_ns, sync_ns};
}

function selfTest() {
  const row = (offset, step) => Array.from({length:N+1}, (_,k) => offset + k*step);
  const a = analyze([], [row(10,25000), row(400010,25000)]);
  assert.equal(a.longestPassingK, 0);
  assert.equal(a.fastestThroughputK, N);
  assert.equal(a.sync_ns[2], N*25000 + 43*400000); // 42 groups of 3 and a tail of 2
  assert.equal(a.sync_ns[N-1], a.elapsed_ns[N-1]);
  const b = analyze([], [row(23,26000), row(7023,25000)]);
  assert.equal(b.fastestThroughputK, 7); // tied for all k >= 7
  assert.equal(b.longestPassingK, N);
  assert.equal(b.cut_ns[7], 0);
  assert.equal(b.sync_ns[63], b.elapsed_ns[N-1]+57000);
}

function report(root, dir) {
  const {traces} = require(resolve(dir, 'sync.cjs'));
  const out = [];
  for (const [id, rows] of traces(root)) {
    assert(['block', 'warp'].includes(id[0]));
    assert.equal(rows.length, id[0] === 'block' ? 170 : 1360);
    out.push(analyze(id, rows));
  }
  assert.equal(out.length, 17);
  return out;
}

if (require.main === module) {
  if (![3, 4].includes(process.argv.length)) throw Error('usage: node cuts.cjs RELEASE [SYNC_DIR]');
  selfTest();
  console.log(JSON.stringify(report(process.argv[2], process.argv[3] || __dirname)));
}
