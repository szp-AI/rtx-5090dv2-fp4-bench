'use strict';
// Input rows are [KiB, wall, event, inner, included] in physical launch order.
// Times are positive integer nanoseconds. A zero KiB reservation is valid.
const need = ok => { if (!ok) throw new Error('invalid timing projection'); };
const zero = () => [0n, 0n, 0n, 0n];

function schedule() {
  const arms = [0, 14, 29, 29, 14, 0];
  const layers = [];
  for (const index of [3, 4]) {
    for (const side of [0, 1]) {
      for (const pair of [0, 1]) layers.push({index, side, pair, ids: []});
    }
  }
  // Four parities of the three bits of the turn number. The second
  // direction reverses the four positions before applying the polarity.
  for (const index of [3, 4]) {
    for (let turn = 0; turn < 8; turn++) {
      const word = [6, 5, 3, 7].map(mask => {
        const x = turn & mask;
        return (x ^ (x >> 1) ^ (x >> 2)) & 1;
      });
      for (const side of [index & 1, 1 - (index & 1)]) {
        const first = (turn & 1) ^ side;
        for (const pair of [first, 1 - first]) {
          const layer = layers[4 * (index - 3) + 2 * side + pair];
          for (let pos = 0; pos < 20; pos++) {
            const bit = word[side ? 3 - (pos % 4) : pos % 4] ^ Number(pos >= 8 && pos < 16);
            if (pos >= 4) layer.ids.push(arms.length);
            arms.push(bit ? (pair ? 0 : 29) : 14);
          }
        }
      }
    }
  }
  need(arms.length === 1286 && layers.every(v => v.ids.length === 128));
  return {arms, layers};
}

function signs(cells) {
  // With n and m samples, min(n,m) * (B/m - A/n) simplifies to
  // (n*B - m*A) / max(n,m). Accumulate a common positive denominator
  // across all cells, retaining all four exact numerators.
  let denominator = 1n;
  const numerator = zero();
  let weight = 0;
  for (const [left, right] of cells.values()) {
    if (!left.n || !right.n) continue;
    const n = BigInt(left.n), m = BigInt(right.n);
    weight += Math.min(left.n, right.n);
    const d = n > m ? n : m;
    for (let j = 0; j < 4; j++) {
      const v = n * right.sum[j] - m * left.sum[j];
      numerator[j] = numerator[j] * d + v * denominator;
    }
    denominator *= d;
  }
  return [weight, ...numerator.map(x => x < 0n ? -1 : x > 0n ? 1 : 0)];
}

function analyze(rows) {
  const {arms, layers} = schedule();
  need(Array.isArray(rows) && rows.length === arms.length);
  const times = rows.map((row, i) => {
    need(Array.isArray(row) && row.length === 5 && row[0] === arms[i]);
    const ns = row.slice(1);
    need(ns.every(v => Number.isSafeInteger(v) && v > 0));
    return ns.map(BigInt);
  });
  return layers.map(({index, side, pair, ids}) => {
    const delta = zero();
    for (const i of ids) {
      const direction = arms[i] === 14 ? -1n : 1n;
      for (let j = 0; j < 4; j++) delta[j] += direction * times[i][j];
    }
    const raw = delta.map(x => {
      need(Number.isSafeInteger(Number(x)));
      return Number(x);
    });
    const checks = [];
    for (let a = 1; a < 16; a++) {
      for (let b = a + 1; b <= 16; b++) {
        const cells = new Map();
        for (const i of ids) {
          if (i < b) continue;
          const key = 32 * arms[i - a] + arms[i - b];
          if (!cells.has(key)) cells.set(key, [{n: 0, sum: zero()}, {n: 0, sum: zero()}]);
          const cell = cells.get(key)[Number(arms[i] !== 14)];
          cell.n++;
          for (let j = 0; j < 4; j++) cell.sum[j] += times[i][j];
        }
        checks.push([a, b, ...signs(cells)]);
      }
    }
    return {index, side, pair, raw, checks};
  });
}

async function main() {
  process.stdin.setEncoding('utf8');
  let source = '';
  for await (const chunk of process.stdin) source += chunk;
  const result = analyze(JSON.parse(source));
  process.stdout.write(JSON.stringify(result) + '\n');
}

main().catch(() => { process.exitCode = 1; });
