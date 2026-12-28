// Node 24: node archive_ticks.cjs R38
// The gcd of these archived values describes only this sample of fields.
'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {createHash} = require('node:crypto');
const {gunzipSync} = require('node:zlib');

function archive(path, digest) {
  const raw = readFileSync(join(process.argv[2], path));
  assert.equal(createHash('sha256').update(raw).digest('hex'), digest);
  const doc = JSON.parse(gunzipSync(raw).toString('utf8'));
  assert.equal(doc.complete, true);
  return doc;
}

function summarize(fields) {
  let gcd = 0n, offGrid = 0;
  for (const ns of fields) {
    assert(Number.isSafeInteger(ns) && ns >= 0);
    let x = BigInt(ns);
    if (x % 100n) ++offGrid;
    while (x) [gcd, x] = [x, gcd % x];
  }
  return [fields.length, Number(gcd), offGrid];
}

function check() {
  assert.equal(process.argv.length, 3);
  const frontier = archive('DV2-Frontier/holdout01.json.gz',
    '4be909d194e8c07589c64707f77a51b2749807b37d3908bddaf28c6d36768a57');
  const fp4 = frontier.rows.filter(r => r.kind === 'fp4');
  assert.equal(fp4.length, 4);
  const host = [], panels = [], events = [];
  for (const {start_ns, end_ns, timed} of fp4) {
    host.push(start_ns, end_ns, timed.wall_ns);
    for (const [begin, end, event] of timed.batches) {
      host.push(begin, end);
      events.push(event);
    }
  }
  for (const doc of [
    archive('DV2-P0/batch01/sparse-steady.json.gz',
      '28104c85fe9fdc67e343ecc19b3fa0c5d5b8f34380e119466d7b01d2b41abc92'),
    archive('DV2-P0/batch03/sparse-confirm.json.gz',
      '01a97199123853f6655f93ae61db0058e8c8f64f310d2dc21e5916851f4dc897')
  ]) {
    assert.equal(doc.kind, 'sparse');
    assert.equal(doc.rows.length, 2);
    for (const row of doc.rows) {
      panels.push(row.wall_ns, ...row.batch_end_ns);
      for (const [t] of row.telemetry) panels.push(t);
    }
  }
  return [host, panels, events].map(summarize);
}

try {
  console.log(JSON.stringify(check()));
} catch {
  console.error('Expected the three pinned public R38 FP4 archives.');
  process.exitCode = 1;
}
