// Offline structure check. Pipe the proposed 288 physical launches as JSON
// to node rotation.cjs. The first launch of each group is an unscored primer.
'use strict';
const {readFileSync} = require('node:fs');
const assert = require('node:assert/strict');

function check(rows) {
  assert(Array.isArray(rows) && rows.length === 288);
  const groups = new Map(), sizes = [1,2,4,8], kinds = ['fp4','int8'];
  let scored = 0;
  for (let base=0; base<rows.length; base+=9) {
    const [kind,input,group] = rows[base];
    assert(kinds.includes(kind) && [0,1].includes(input));
    assert(Number.isInteger(group) && group >= 0 && group < 8);
    const key = [kind,input,group].join('/');
    assert(!groups.has(key));
    const sequence = [];
    for (let j=0; j<9; ++j) {
      const row = rows[base+j];
      assert(Array.isArray(row) && row.length === 6);
      assert.deepEqual(row.slice(0,4),[kind,input,group,j-1]);
      const col = sizes.indexOf(row[4]), detail = row[5];
      assert(col !== -1 && [0,1].includes(detail));
      sequence.push(2*col + detail);
      if (j) ++scored;
    }
    assert.equal(sequence[0],sequence[1]);
    assert.equal(new Set(sequence.slice(1)).size,8);
    groups.set(key,sequence);
  }

  const get = (kind,input,g) => groups.get([kind,input,g].join('/'));
  let strata=0, position_cells=0, transition_cells=0;
  for (const kind of kinds) for (const input of [0,1]) {
    const primers = new Set(), positions = new Set(), edges = new Set();
    for (let g=0; g<8; ++g) {
      const seq = get(kind,input,g);
      assert(seq);
      primers.add(seq[0]);
      for (let j=1; j<=8; ++j) {
        positions.add(8*(j-1)+seq[j]);
        // Actual adjacent rows, including primer -> first score.
        edges.add(8*seq[j-1]+seq[j]);
      }
    }
    assert.equal(primers.size,8);
    assert.equal(positions.size,64);
    assert.equal(edges.size,64);
    position_cells += positions.size;
    transition_cells += edges.size;
    ++strata;
  }

  let reverse_pairs=0, matched_orders=0;
  for (let g=0; g<8; ++g) {
    for (const kind of kinds) {
      assert.deepEqual(get(kind,0,g).slice(1).reverse(),get(kind,1,g).slice(1));
      ++reverse_pairs;
    }
    for (const input of [0,1]) {
      assert.deepEqual(get('fp4',input,g),get('int8',input,g));
      ++matched_orders;
    }
  }
  return {rows:rows.length, scored, primers:groups.size, strata,
          position_cells, transition_cells, reverse_pairs, matched_orders};
}

try {
  assert.equal(process.argv.length,2);
  console.log(JSON.stringify(check(JSON.parse(readFileSync(0,'utf8')))));
} catch {
  console.error('Invalid rotation schedule.');
  process.exitCode = 1;
}
