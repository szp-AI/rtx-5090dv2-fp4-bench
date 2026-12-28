'use strict';
// Node 24. Feed the physical launch schedule as a JSON array on stdin.
// The delay is a synthetic negative control and is never a device timing.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const pairs = [[14,29], [14,0]];
const intro = [0,14,29,29,14,0].map((k,i) =>
  [i < 3 ? 'layout' : 'warm', Number(i >= 3), 0, -1, -1, -1, k]);

function inspect(rows) {
  assert(Array.isArray(rows) && rows.length === 1286, 'schedule length');
  assert.deepEqual(rows.slice(0,6),intro,'layout and warmup');
  const layers = new Map();
  const key = (index,side,pair) => [index,side,pair].join('/');
  for (const index of [3,4]) for (const side of [0,1]) for (const pair of [0,1]) {
    layers.set(key(index,side,pair), {
      blocks:new Map(), ones:Array(16).fill(0),
      four:new Uint8Array(8*16), five:new Uint8Array(4*32),
      moments:[0,1].map(() => [0n,0n,0n,0n]), delayed:[0,0],
    });
  }
  for (let start=6; start<rows.length; start+=20) {
    const [,index,side,pair,rotation] = rows[start];
    assert([3,4].includes(index) && [0,1].includes(side) && [0,1].includes(pair), 'layer');
    assert(Number.isSafeInteger(rotation) && rotation >= 0 && rotation < 8, 'rotation');
    const layer = layers.get(key(index,side,pair));
    assert(!layer.blocks.has(rotation),'duplicate group');
    const scores = [], counts = [0,0], positionSums = [0,0];
    const bit = i => pairs[pair].indexOf(rows[i][6]);
    for (let pos=-4; pos<16; pos++) {
      const i = start+4+pos, row = rows[i], x = bit(i);
      assert(x !== -1,'arm outside pair');
      assert.deepEqual(row,[pos<0?'prime':'score', index,side,pair,rotation,
                            pos<0?pos:pos%8,pairs[pair][x]],'physical row');
      if (pos < 0) continue;
      // Use the four observed primer bits. The middle two quarters invert S.
      assert.equal(x,bit(start+pos%4)^Number(pos>=4 && pos<12),'quarter pattern');
      scores.push(x);
      counts[x]++;
      positionSums[x]+=pos;
      layer.ones[pos]+=x;
      // Reconstruct preceding arms from actual adjacent launches, including
      // the unscored ones. Position is derived from the physical row offset.
      let word = 0;
      for (let j=i-4; j<=i; j++) word = 2*word+bit(j);
      layer.four[16*(pos%8)+(word & 15)]++;
      layer.five[32*(pos%4)+word]++;
      const ordinal = BigInt(i);
      for (let degree=0; degree<=3; degree++)
        layer.moments[x][degree] += ordinal**BigInt(degree);
      if (rows[i-3][6] === 14 && rows[i-2][6] === 29 && rows[i-1][6] === 29)
        layer.delayed[x]++;
    }
    assert.deepEqual(counts,[8,8],'group counts');
    assert.deepEqual(positionSums,[60,60],'group position sums');
    layer.blocks.set(rotation,scores);
  }
  const effects = [];
  for (const pair of [0,1]) {
    const affected = [0,0], ms = [0,0];
    for (const index of [3,4]) {
      const forward = layers.get(key(index,0,pair)), backward = layers.get(key(index,1,pair));
      for (const layer of [forward,backward]) {
        assert.equal(layer.blocks.size,8,'group coverage');
        assert(layer.ones.every(n=>n===4),'physical position');
        assert(layer.four.every(n=>n===1),'three predecessors and arm by position');
        assert(layer.five.every(n=>n===1),'four predecessors and arm by quarter position');
        assert.equal(layer.moments[0][0],64n,'arm count');
        assert.deepEqual(layer.moments[0],layer.moments[1],'global position moments');
        assert.equal(layer.delayed[0],layer.delayed[1],'synthetic history bias');
        for (const arm of [0,1]) {
          affected[arm]+=layer.delayed[arm];
          ms[arm]+=30*Number(layer.moments[arm][0])+8*layer.delayed[arm];
        }
      }
      for (const [rotation,x] of forward.blocks)
        assert.deepEqual(backward.blocks.get(rotation),x.slice().reverse(),'direction mismatch');
    }
    effects.push({kib:pairs[pair],affected,score_ms:ms,first_over_second:ms[1]/ms[0]});
  }
  return {launches:rows.length,primers:64*4,scored:64*16,layers:layers.size,per_arm_per_layer:64,
    four_bit_cells:layers.size*8*16,five_bit_cells:layers.size*4*32,
    equal_global_index_moments:[0,1,2,3],
    synthetic:{base_ms:30,previous_kib:[14,29,29],extra_ms:8,pairs:effects}};
}
if (require.main===module) {
  try {
    const rows = JSON.parse(fs.readFileSync(0,'utf8'), (k,v,ctx) => {
      if (typeof v === 'number')
        assert(Number.isSafeInteger(v) && /^-?\d+$/.test(ctx.source),'integer field');
      return v;
    });
    console.log(JSON.stringify(inspect(rows)));
  } catch (e) {
    console.error(e instanceof assert.AssertionError ? e.message.split('\n')[0] : 'invalid schedule');
    process.exitCode=1;
  }
}
module.exports={inspect};
