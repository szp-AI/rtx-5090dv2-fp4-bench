// node cover_check.cjs
// Exact enumeration of unordered sets of eight 20-bit strings. No inputs.
// Physical-column counts, reversal and across-group trends are NOT filters.
'use strict';
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');

// Most significant bit first: four unscored primers, then sixteen scores.
// The low 128 cells encode (position mod 8, last four bits) and the high
// 128 encode (position mod 4, last five bits), both including the score.
const cell = Array.from({length: 256}, (_, i) => 1n << BigInt(i));
const all = (1n << 256n) - 1n;
function mask(row, interior) {
  let seen = 0n;
  for (let j = 0; j < 16; ++j) {
    const prefix = row >>> (15 - j);
    if (!interior || j >= 3) {
      const bit = cell[16 * (j % 8) + (prefix & 15)];
      if (seen & bit) return null;
      seen |= bit;
    }
    if (!interior || j >= 4) {
      const bit = cell[128 + 32 * (j % 4) + (prefix & 31)];
      if (seen & bit) return null;
      seen |= bit;
    }
  }
  return seen;
}

function rows() {
  let scoreRows = 0, candidateRows = 0;
  const vertices = [], masks = new Set();
  for (let score = 0; score < 65536; ++score) {
    let ones = 0, moment = 0;
    for (let j = 0; j < 16; ++j) {
      if ((score >>> (15 - j)) & 1) {
        ++ones;
        moment += j;
      }
    }
    if (ones !== 8 || moment !== 60) continue;
    ++scoreRows;
    const core = mask(score, true), choices = [];
    for (let lead = 0; lead < 16; ++lead) {
      const row = (lead << 16) | score;
      const full = mask(row, false);
      if (full === null) continue;
      assert(core !== null && (core & full) === core);
      masks.add(full);
      choices.push({text: row.toString(2).padStart(20, '0'), extra: full ^ core});
      ++candidateRows;
    }
    if (choices.length) vertices.push({core, choices});
  }
  return {scoreRows, candidateRows, candidateMasks: masks.size, vertices};
}

function solve(vertices) {
  // First find all eight-cliques of compatible score suffixes. Distinct
  // primers cannot rescue a collision wholly inside two 16-bit suffixes.
  // Strictly increasing vertex indices also forbid reusing a score row.
  const edges = vertices.map((v, i) => {
    const adjacent = new Set();
    for (let j = i + 1; j < vertices.length; ++j) {
      if (!(v.core & vertices[j].core)) adjacent.add(j);
    }
    return adjacent;
  });
  const solutions = [], selected = [], strings = [];
  let cliques = 0;
  function primers(occupied) {
    if (strings.length === 8) {
      assert.equal(occupied, all);
      solutions.push(strings.slice().sort().join(' '));
      return;
    }
    // Assign primers in the same fixed suffix order, no pivot heuristic.
    for (const {text, extra} of vertices[selected[strings.length]].choices) {
      if (occupied & extra) continue;
      strings.push(text);
      primers(occupied | extra);
      strings.pop();
    }
  }
  function extend(pool, occupied) {
    if (selected.length === 8) {
      ++cliques;
      primers(occupied);
      return;
    }
    for (let k = 0; k <= pool.length + selected.length - 8; ++k) {
      const i = pool[k];
      selected.push(i);
      extend(pool.slice(k + 1).filter(j => edges[i].has(j)), occupied | vertices[i].core);
      selected.pop();
    }
  }
  extend(vertices.map((_, i) => i), 0n);
  return {cliques, solutions};
}

function census(solutions) {
  const distinct = new Set(), signatures = new Set();
  const repeats = Array(12).fill(0);
  let balanced = 0, opposite = 0;
  for (const solution of solutions) {
    const group = solution.split(' ');
    const columns = Array(16).fill(0);
    let matches = 0;
    for (const row of group) {
      distinct.add(row);
      for (let i = 0; i < 16; ++i) {
        columns[i] += Number(row[4 + i]);
        if (i >= 4 && row[4 + i] === row[4 + i - 8]) {
          ++repeats[i - 4];
          ++matches;
        }
      }
    }
    if (columns.every(n => n === 4)) ++balanced;
    if (!matches) ++opposite;
  }
  // Post hoc characterization. Neither form nor complement equivalence
  // was assumed when building vertices or searching for solutions.
  let template = 0, complements = 0;
  for (const row of distinct) {
    const s = row.slice(0, 4), inv = s.replace(/[01]/g, b => b === '1' ? '0' : '1');
    if (row === s + s + inv + inv + s) ++template;
    const value = parseInt(row, 2), reverseBits = value ^ 0xfffff;
    const covered = mask(value, false);
    signatures.add(covered);
    if (value < reverseBits && distinct.has(reverseBits.toString(2).padStart(20, '0')) &&
        mask(reverseBits, false) === covered) ++complements;
  }
  const canonical = solutions.sort().join('\n') + '\n';
  return {unordered_solutions: solutions.length,
    duplicate_solutions: solutions.length - new Set(solutions).size,
    distinct_solution_rows: distinct.size, distinct_solution_masks: signatures.size,
    ss_not_s_not_s_s_rows: template, equal_mask_complement_pairs: complements,
    balanced_columns_solutions: balanced,
    opposite_everywhere_solutions: opposite, lag8_same_counts_pos4_to15: repeats,
    sha256: createHash('sha256').update(canonical, 'ascii').digest('hex')};
}

const {scoreRows, candidateRows, candidateMasks, vertices} = rows();
const {cliques, solutions} = solve(vertices);
assert(solutions.length > 0);
console.log(JSON.stringify({score_rows: scoreRows, lead_options: 16, raw_rows: scoreRows * 16,
  repeated_cell_rows: scoreRows * 16 - candidateRows, candidate_rows: candidateRows,
  distinct_candidate_masks: candidateMasks, duplicate_candidate_masks: candidateRows - candidateMasks,
  compatible_suffixes: vertices.length, suffix_cliques: cliques, ...census(solutions)}));
