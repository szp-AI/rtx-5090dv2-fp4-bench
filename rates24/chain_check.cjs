'use strict';
// Read {depth, kind, body} from stdin. The caller separately verifies that
// no intervening non-OMMA instruction defines an accumulator register.
const {readFileSync} = require('node:fs');

function need(ok, why) {
  if (!ok) throw new Error(why);
}

function reg(text) {
  const m = /^R(\d+)(?:\.reuse)?$/i.exec(text.trim());
  need(m && Number(m[1]) < 255, 'expected a physical register');
  return Number(m[1]);
}

function check({kind, depth, body}) {
  need(kind === 'split' || kind === 'even', 'unknown layout');
  need(Array.isArray(body) && Number.isSafeInteger(depth) && depth > 0, 'loop format');
  const ops = [], destinations = new Set(), pairs = new Set();
  for (const line of body) {
    need(typeof line === 'string', 'instruction format');
    if (!/\bOMMA\b/i.test(line)) continue;
    const m = /^\s*OMMA\.SF\.SP\.168128\.F32\.E2M1\.E2M1\.E8\.4X\s+(.+)$/i.exec(line);
    need(m, 'unexpected or predicated OMMA');
    const args = m[1].split(',');
    need(args.length === 8, 'OMMA arity');
    const [d, a, b, c] = args.slice(0, 4).map(reg);
    const ab = a + ',' + b;
    ops.push({d, c, ab});
    destinations.add(d);
    pairs.add(ab);
  }
  const n = ops.length;
  need(n === 24*depth, 'OMMA count');
  const previous = new Array(n), consumed = new Set(), histogram = new Map();
  // Read C before writing D, including when C and D are the same. Scan
  // backwards over exactly one cycle in OMMA ordinals, ignoring other ops.
  for (let i = 0; i < n; i++) {
    const c = ops[i].c;
    let gap = 1;
    while (gap <= n && ops[(i+n-gap)%n].d !== c) ++gap;
    need(gap <= n, 'missing cyclic producer');
    const writer = (i+n-gap)%n;
    need(!consumed.has(writer), 'producer read more than once');
    consumed.add(writer);
    previous[i] = writer;
    histogram.set(gap, (histogram.get(gap) || 0) + 1);
  }
  let chains = 0;
  const seen = new Uint8Array(n);
  for (let first = 0; first < n; ++first) {
    if (seen[first]) continue;
    let i = first, length = 0, wraps = 0;
    do {
      need(!seen[i] && ops[i].ab === ops[first].ab, 'merged chain or changing A/B');
      seen[i] = 1;
      ++length;
      if (previous[i] >= i) ++wraps;
      i = previous[i];
    } while (i !== first);
    need(length === depth && wraps === 1, 'chain length or back edge');
    ++chains;
  }
  need(chains === 24, 'chain count');
  return {chains, distinct_d: destinations.size, renamed: ops.filter(o => o.d !== o.c).length,
          gaps: [...histogram].sort((a,b) => a[0]-b[0]), ab: pairs.size};
}

try {
  console.log(JSON.stringify(check(JSON.parse(readFileSync(0, 'utf8')))));
} catch (error) {
  console.error('chain_check: ' + error.message);
  process.exitCode = 1;
}
