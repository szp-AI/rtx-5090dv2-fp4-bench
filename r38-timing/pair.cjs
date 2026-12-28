// Node 24, built-ins only. Usage: node pair.cjs <release/r38>
// The observable unit is a complete checked batch, not an isolated GPU launch.
'use strict';
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { gunzipSync } = require('node:zlib');

const sources = [
  ['batch01', 'sparse', 'steady', '28104c85fe9fdc67e343ecc19b3fa0c5d5b8f34380e119466d7b01d2b41abc92'],
  ['batch03', 'sparse', 'confirm', '01a97199123853f6655f93ae61db0058e8c8f64f310d2dc21e5916851f4dc897'],
  ['batch01', 'integer', 'steady', '6472d3e010dde1cbe8a5a0394bb8a4f792eb57a35df22a408dcc1e13662bbea1'],
  ['batch01', 'integer', 'confirm', 'add4898d2303ae80ccabbebb8528ec362dd9b34615c71a075d80f7c8243d28f3'],
];
const kinds = {
  sparse: { perBatch: 16, perLaunch: 4380866641920n, arms: ['snake2', 'rows4'] },
  integer: { perBatch: 2, perLaunch: 10952166604800n, arms: ['planar128', 'base160'] },
};

// Every batch in a window has equal work. Compare n/ns by exact products.
function peaks(edges) {
  const total = edges.length - 1;
  assert(Number.isSafeInteger(total * edges[total]));
  const limits = [0, 1e9, 10e9];
  const best = limits.map(() => ({ n: 0, ns: 1 }));
  for (let left = 0; left < total; ++left) {
    for (let right = left + 1; right <= total; ++right) {
      const n = right - left, ns = edges[right] - edges[left];
      for (let k = 0; k < limits.length && ns >= limits[k]; ++k) {
        const b = best[k];
        const lhs = n * b.ns, rhs = b.n * ns;
        if (lhs > rhs || (lhs === rhs && n < b.n)) {
          b.n = n;
          b.ns = ns;
        }
      }
    }
  }
  assert(best.every(b => b.n > 0));
  return best;
}

function measure(row, spec) {
  const { name, wall_ns, batch_end_ns: ends, telemetry } = row;
  const n = ends.length, edges = [0, ...ends];
  assert(n >= 2 && edges[n - 1] < 60e9 && edges[n] >= 60e9);
  assert(Number.isSafeInteger(wall_ns) && row.stop_ns - row.start_ns === wall_ns);
  assert(wall_ns >= edges[n] && wall_ns - edges[n] < 1e8);
  assert(row.launches === n * spec.perBatch && row.all_checked === row.launches);
  assert(row.fault_rejected === true && row.observed === row.reference);
  const work = BigInt(row.launches) * spec.perLaunch;
  assert.equal(row.operations, work);
  let observed_ns = 0, no_sample_ns = 0, no_sample_batches = 0, cursor = 0;
  assert(telemetry.length > 0);
  for (let i = 0; i < n; ++i) {
    const start = edges[i], end = edges[i + 1];
    assert(Number.isSafeInteger(end) && end > start && end - start < 1e9);
    // The sample is taken before the batch is submitted. Its timestamp
    // includes the gap since the prior batch, not just the monitor call.
    const before = cursor;
    while (cursor < telemetry.length && telemetry[cursor][0] <= end) {
      const t = telemetry[cursor][0];
      assert(Number.isSafeInteger(t) && t >= start);
      assert(cursor === 0 || t > telemetry[cursor - 1][0]);
      observed_ns += t - start;
      ++cursor;
    }
    if (cursor === before) {
      no_sample_ns += end - start;
      ++no_sample_batches;
    }
  }
  assert.equal(cursor, telemetry.length);
  assert.equal(n - no_sample_batches, telemetry.length);
  assert(observed_ns + no_sample_ns <= edges[n]);
  // Preserve wall_ns, including the small final tail. Peaks and batch-only
  // diagnostics use the recorded completion edges without padding the tail.
  return { name, wall_ns, work: work.toString(), n, observed_ns, no_sample_ns,
           no_sample_batches, best: peaks(edges) };
}

function audit(root) {
  const windows = [];
  for (const [folder, kind, stage, digest] of sources) {
    const bytes = readFileSync(join(root, 'DV2-P0', folder, kind + '-' + stage + '.json.gz'));
    assert.equal(createHash('sha256').update(bytes).digest('hex'), digest);
    // JSON work counts exceed Number.MAX_SAFE_INTEGER. Use the original token.
    const doc = JSON.parse(gunzipSync(bytes).toString('utf8'), (key, value, context) =>
      key === 'operations' ? BigInt(context.source) : value);
    assert(doc.complete === true && doc.kind === kind && doc.stage === stage);
    const spec = kinds[kind], order = spec.arms.slice();
    if (stage === 'confirm') order.reverse();
    assert.deepEqual(doc.rows.map(row => row.name), order);
    for (const row of doc.rows) windows.push(measure(row, spec));
  }
  return { windows };
}

try {
  if (process.argv.length !== 3) throw new Error();
  console.log(JSON.stringify(audit(process.argv[2])));
} catch {
  console.error('Pair audit failed. Expected the four pinned DV2-P0 records under the supplied r38 root.');
  process.exitCode = 1;
}
