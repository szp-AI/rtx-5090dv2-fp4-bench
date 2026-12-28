'use strict';
// Offline cross-check. Read one {tick, rows} object on stdin. All times
// are integer nanoseconds relative to the first entry. Only checked may move.
const {readFileSync} = require('node:fs');

function requireValue(ok, message) {
  if (!ok) throw new Error(message);
}

function safe(x) {
  const n = Number(x);
  requireValue(Number.isSafeInteger(n) && BigInt(n) === x, 'unsafe result');
  return n;
}

function check({tick, rows}) {
  requireValue(Number.isSafeInteger(tick) && tick > 0, 'invalid tick');
  requireValue(Array.isArray(rows) && rows.length > 0, 'missing rows');
  const step = BigInt(tick);
  const layers = Array.from({length: 8}, () => ({
    counts: [0n, 0n], raw: 0n, low: 0n, high: 0n, span: 0n
  }));
  let expectedStart = 0n;
  for (const [j, row] of rows.entries()) {
    requireValue(Array.isArray(row) && row.length === 6 &&
                 row.every(Number.isSafeInteger), 'invalid row ' + j);
    const [kib, layer] = row;
    requireValue([0, 14, 29].includes(kib) && layer >= -1 && layer < 8,
                 'invalid arm or layer ' + j);
    const times = row.slice(2).map(BigInt);
    requireValue(times.every(t => t >= 0n && t % step === 0n), 'off grid ' + j);
    const [start, postExit, checked, cap] = times;
    const first = postExit + step;
    requireValue(start === expectedStart && start < postExit &&
                 first <= checked && checked <= cap, 'invalid interval ' + j);
    // The last cap excludes the forced guard start. Other caps are exactly
    // the next entry and permit equality with that entry.
    expectedStart = j + 1 === rows.length ? cap + step : cap;
    if (layer === -1) continue;
    requireValue(kib === 14 || kib === (layer % 2 ? 0 : 29), 'wrong pair ' + j);
    const g = layers[layer];
    const other = kib !== 14;
    const sign = other ? 1n : -1n;
    g.counts[Number(other)]++;
    g.raw += sign * (checked - start);
    // Entries are fixed, so taking opposite extremes per arm is attainable.
    g.low += sign * ((other ? first : cap) - start);
    g.high += sign * ((other ? cap : first) - start);
    g.span += sign * (expectedStart - start);
  }
  return layers.map(({counts: [a, b], raw, low, high, span}, i) => {
    requireValue(a > 0n && a === b, 'missing or unmatched arms in layer ' + i);
    requireValue(low <= raw && raw <= high, 'inconsistent bounds ' + i);
    return [a, raw, low, high, span].map(safe);
  });
}

try {
  const result = check(JSON.parse(readFileSync(0, 'utf8')));
  process.stdout.write(JSON.stringify(result) + '\n');
} catch (error) {
  process.stderr.write('return_check: ' + error.message + '\n');
  process.exitCode = 1;
}
