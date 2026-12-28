'use strict';
// node prior24.cjs R38_ROOT
// Per tag: grid, warps/CTA, fragments/warp, CTA capacity/SM, minimum waves,
// OMMA/warp/launch, summed wall ns, summed event ns. Divide each time sum
// by 16 for a per-launch mean. Counter collection is a separate experiment.
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {gunzipSync} = require('node:zlib');
const assert = require('node:assert/strict');

const digest = 'd815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c';
const tags = ['q0', 'Or4x1s0O1', 'O16', 'Or16', 'O8r', 'O8c', 'O4', 'O2'];
const sms = 170;

function audit(root) {
  const bytes = fs.readFileSync(path.join(root, 'g1', 'wave01', 'waves.json.gz'));
  assert.equal(createHash('sha256').update(bytes).digest('hex'), digest);
  const data = JSON.parse(gunzipSync(bytes).toString('utf8'));
  assert(data.complete && data.scored === false);
  const all = Object.keys(data.images);
  assert.equal(all.length, 17);
  assert.deepEqual(all.filter(k => data.images[k].layout.qmma === 0), tags);
  const screen = data.rows.filter(r => r.phase === 'screen');
  assert.equal(data.plan.length, 2);
  const planned = [];
  for (const [i, orders] of data.plan.entries()) {
    assert.equal(orders.length, 2);
    assert.deepEqual([...orders[0]].sort(), [...all].sort());
    assert.deepEqual([...orders[0]].reverse(), orders[1]);
    for (const [side, order] of orders.entries()) {
      for (const tag of order) {
        const large = Number(data.images[tag].layout.grid !== 510);
        planned.push([tag, String(i+1) + large, side, 4]);
      }
    }
  }
  assert.deepEqual(screen.map(r => [r.tag, r.key, r.side, r.count]), planned);
  const tensor = data.ranges.tensor;
  const profile = data.rows.filter(r => r.phase === 'tensor');
  assert(tensor.manual && tensor.passes === 1 && tensor.dropped === 0);
  assert.equal(tensor.metrics[3], 'sm__inst_executed_pipe_tensor.sum');
  for (const a of [tensor.raw, tensor.planned, tensor.ms, profile]) assert.equal(a.length, 34);
  const result = {};
  for (const tag of tags) {
    const im = data.images[tag], g = im.layout;
    const grid = g.grid, warps = im.nt / 32, capacity = data.loaded[tag];
    // Each unshared m16n8 fragment accounts for 128 distinct output words.
    const fragments = g.words / (grid * warps * 16 * 8);
    const perWarp = 2 * g.rounds * fragments;
    const count = grid * warps * perWarp;
    assert([grid, warps, capacity, fragments, perWarp].every(n => Number.isSafeInteger(n) && n > 0));
    assert(g.tag === tag && g.nt === im.nt && im.resident_ctas === capacity);
    assert(im.sites.OMMA > 0 && !im.sites.QMMA && g.omma === count && count === 2139095040);
    assert(g.ops === count * 2 * 16 * 8 * 128 && g.ops === 70093866270720);
    if (g.tiles) assert.equal(g.tiles[0] * g.tiles[1], fragments);
    const batches = screen.filter(r => r.tag === tag);
    assert.equal(batches.length, 4);
    let wall = 0, event = 0;
    for (const r of batches) {
      const input = data.inputs[r.key];
      assert(input.rounds === g.rounds && input.words === g.words);
      assert(r.words === 4 * g.words && r.errors === 0 && r.canaries === true);
      for (const sample of [r.pre, r.post]) {
        assert(sample.limit === 400 && sample.C < 65 && !(sample.flags & 232));
      }
      assert(Number.isSafeInteger(r.wall_ns) && r.wall_ns > 20000000 && r.wall_ns < 1400000000);
      assert(Number.isSafeInteger(r.event_ns) && r.event_ns > 20000000 && r.event_ns < 1200000000);
      wall += r.wall_ns;
      event += r.event_ns;
    }
    const j = all.indexOf(tag);
    for (const i of [j, 33-j]) {
      const row = profile[i], counter = tensor.raw[i];
      const label = ['x' + String(i).padStart(2, '0'), tag, grid, warps].join('_');
      assert(row.tag === tag && row.count === 1 && row.side === Number(i >= 17));
      assert(row.words === g.words && row.errors === 0 && row.canaries === true);
      assert(tensor.ms[i] === row.wall_ns / 1e6 && tensor.planned[i] === label);
      assert(counter.name === label && counter.counters[3] === count);
    }
    // Capacity gives a lower bound, not an observed synchronized wave count.
    result[tag] = [grid, warps, fragments, capacity, Math.ceil(grid / (sms * capacity)),
                   perWarp, wall, event];
  }
  return result;
}

try {
  assert.equal(process.argv.length, 3);
  console.log(JSON.stringify(audit(process.argv[2])));
} catch {
  console.error('R38 wave replay failed. Supply the original r38 directory.');
  process.exitCode = 1;
}
