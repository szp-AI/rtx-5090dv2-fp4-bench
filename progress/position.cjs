// Offline only. Read the physical rows of either 288-launch schedule from stdin.
'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');

function analyze(rows) {
  assert(Array.isArray(rows) && rows.length === 288);
  const kinds = ['int8', 'fp4'];
  const index = Array.from({length: 8}, (_, i) => i);
  const strata = kinds.map(() => [new Map(), new Map()]);
  for (let i = 0; i < rows.length; i += 9) {
    const [kind, input, group] = rows[i];
    assert(kinds.includes(kind) && [0, 1].includes(input) && index.includes(group));
    const groups = strata[kinds.indexOf(kind)][input];
    assert(!groups.has(group));
    const sequence = rows.slice(i, i + 9).map((row, j) => {
      assert(Array.isArray(row) && row.length === 6);
      assert.deepEqual(row.slice(0, 4), [kind, input, group, j - 1]);
      const size = [1, 2, 4, 8].indexOf(row[4]);
      assert(size >= 0 && [0, 1].includes(row[5]));
      return 2 * size + row[5];
    });
    assert.equal(sequence[0], sequence[1]);
    assert.equal(new Set(sequence.slice(1)).size, 8);
    groups.set(group, sequence);
  }

  return kinds.map((kind, k) => {
    const groups = strata[k];
    for (const g of index) {
      assert.deepEqual(groups[0].get(g).slice(1).reverse(), groups[1].get(g).slice(1));
      for (const s of [0, 1]) assert.deepEqual(groups[s].get(g), strata[0][s].get(g));
    }
    // Index predecessors by the current arm, independently of the group number.
    const prior = groups.map(layer => {
      const positions = index.map(() => new Map());
      const edges = new Set();
      for (const row of layer.values()) {
        for (const j of index) {
          const a = row[j], b = row[j + 1];
          positions[j].set(b, a);
          edges.add(8 * a + b);
        }
      }
      assert.equal(edges.size, 64);
      assert(positions.every(column => column.size === 8));
      return positions.slice(1);  // Exclude primer -> first score from diagnostics.
    });

    const tables = [[], []], sameBlocks = [[], []], samePrior = [], unionBlocks = [];
    for (let j = 0; j < 7; ++j) {
      const blockPairs = new Set();
      let shared = 0;
      for (const b of index) if (prior[0][j].get(b) === prior[1][j].get(b)) ++shared;
      samePrior.push(shared);
      for (const s of [0, 1]) {
        const table = [0, 0, 0, 0];  // previous/current detail: 00, 01, 10, 11
        let equal = 0;
        for (const [b, a] of prior[s][j]) {
          ++table[2 * (a % 2) + b % 2];
          if ((a >> 1) === (b >> 1)) ++equal;
          blockPairs.add(4 * (a >> 1) + (b >> 1));
        }
        tables[s].push(table);
        sameBlocks[s].push(equal);
      }
      unionBlocks.push(blockPairs.size);
    }
    return {kind, tables, sameBlocks, samePrior, unionBlocks};
  });
}

try {
  assert.equal(process.argv.length, 2);
  console.log(JSON.stringify(analyze(JSON.parse(readFileSync(0, 'utf8')))));
} catch {
  console.error('Invalid rotation schedule.');
  process.exitCode = 1;
}
