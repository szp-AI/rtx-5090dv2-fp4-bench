'use strict';
// Backward register slicing for the two fixed listings and their scale probes.
// Input is {row: [...], weave: [...]}. PCs are static instruction ordinals.
// This checker does not model memory addresses or execute device instructions.
const {readFileSync} = require('node:fs');
const OMMA = 'OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X';
const LD1 = 'LDG.E.CONSTANT', LD4 = 'LDG.E.128.CONSTANT';
const markers = {row:120, weave:128, rot1:116, rot2:172, rot4:112, rot5:112, rot6:112,
                 cols:128, part1:128, part2:128, near1:128, near2:128};
const single = new Set(['LDC', 'S2R', 'IADD', 'LOP3.LUT', 'LEA', 'LEA.HI',
  'LEA.HI.X', 'IMAD', 'IMAD.SHL.U32', 'SHF.R.U32.HI', 'MOV', LD1]);
const double = new Set(['CS2R', 'LDC.64', 'IMAD.WIDE.U32', 'IADD.64']);
const other = new Set(['ISETP.NE.U32.AND', 'ISETP.NE.U32.OR', 'ISETP.EQ.U32.AND',
  'PLOP3.LUT', 'S2UR', 'LDCU.64', 'UMOV', 'UIADD3', 'UISETP.NE.U32.AND',
  'STG.E', 'BRA', 'BRA.U', 'EXIT', 'NOP']);

function need(b, why) {
  if (!b) throw new Error(why);
}

function reg(x) {
  const m = /^R(\d+)(?:\.reuse)?$/.exec(x);
  need(m && Number(m[1]) < 255, 'expected GPR');
  return Number(m[1]);
}

function decode(line, pc) {
  const [op, ...parts] = line.replace(/^@!?U?P(?:0|T) /, '').split(' ');
  const args = parts.join(' ').split(/, */);
  const width = single.has(op) ? 1 : double.has(op) ? 2 : [LD4,OMMA].includes(op) ? 4 : 0;
  need(width || other.has(op), 'unsupported opcode at ' + pc);
  const d = width ? reg(args[0]) : -1;
  if (width) need(d % width === 0 && d + width <= 255, 'invalid destination');
  const info = {op, pc, d, width};
  if (op === OMMA) {
    need(args.length === 8 && args[6] === 'URZ' && args[7] === '0x0', 'OMMA format');
    const c = args[3] === 'RZ' ? null : reg(args[3]);
    const [a,b,m,s] = [1,2,4,5].map(j => reg(args[j]));
    need(!(a%4 || b%4 || (c !== null && c%4) || m%2), 'unaligned inputs');
    Object.assign(info, {a,b,c,m,s});
  } else if (op === 'STG.E') {
    need(args.length === 2, 'store width');
    info.src = reg(args[1]);
  } else if (op === 'MOV') {
    need(args.length === 2, 'MOV width');
    info.src = args[1] === 'RZ' ? null : reg(args[1]);
  } else if (op === 'CS2R') {
    need(args.length === 2 && args[1] === 'SRZ', 'expected zero pair');
  }
  return info;
}

function paths(lines, tag) {
  need(Array.isArray(lines) && lines.length === 944 &&
       lines.every(x => typeof x === 'string'), 'unexpected listing');
  const s = lines.map(x => x.trim().replace(/\s+/g, ' '));
  const shift = Number(s[112] === '@P0 BRA 0xa80');
  const init = 167+shift, loop = 216+shift, tail = 608+shift, exit = 930+shift;
  const target = pc => '0x'+(pc*16).toString(16);
  const fixed = new Map([
    [9,'@P0 EXIT'], [17,'@P0 BRA 0x150'], [20,'@P0 EXIT'], [23,'@!P0 BRA 0x1a0'],
    [25,'@P0 EXIT'], [42,'ISETP.NE.U32.AND P0, PT, R76, 0x1, PT'],
    [112,'@P0 BRA '+target(init)], [init-1,'BRA '+target(tail)],
    [loop-1,'UMOV UR4, URZ'], [loop+4,'UIADD3 UR4, UPT, UPT, UR4, 0x10, URZ'],
    [loop+5,'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT'],
    [tail-1,'BRA.U UP0, '+target(loop)], [exit,'EXIT'], [exit+1,'BRA '+target(exit+1)]
  ]);
  for (const p of [init-3,init-2,tail-3,tail-2])
    fixed.set(p, '@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ');
  for (const [pc, line] of fixed) need(s[pc] === line, 'control mismatch at '+pc);
  const ins = s.map(decode);
  for (const {pc, op} of ins) {
    if (/^@/.test(s[pc]) || ['BRA','BRA.U','EXIT'].includes(op))
      need(fixed.has(pc), 'unexpected control at '+pc);
    if (pc > exit+1) need(op === 'NOP', 'padding');
  }
  const pre = ins.slice(0,113), end = ins.slice(tail,exit);
  const zero = ins.slice(init,loop-1), body = ins.slice(loop,tail);
  need(zero.every(x => x.op === 'CS2R'), 'zero initialization');
  need(pre.filter(x => x.op === LD1).length === 9 &&
       pre.filter(x => x.op === LD4).length === 18, 'load count');
  const stores = end.filter(x => x.op === 'STG.E');
  need(stores.length === 96 && stores[4].src === markers[tag], 'store profile');
  // The early input guards have no stores or input vector loads. The two
  // unrolled main passes have distinct dynamic occurrences of each static PC.
  return {layout: pre.concat(ins.slice(113,init),end),
          main: pre.concat(ins.slice(init,loop),body,body,end)};
}

function reverse(trace, main) {
  const n = main ? 32 : 2;
  const sources = new Map(), used = new Uint8Array(trace.length), rows = [];
  // Find the last reaching write, following copies at their own read times.
  function producer(at, r) {
    while (at > 0) {
      const v = trace[--at], offset = r - v.d;
      if (offset < 0 || offset >= v.width) continue;
      if (v.op !== 'MOV') return {at, v, offset};
      need(v.src !== null, 'unexpected zero move');
      r = v.src;
    }
    throw new Error('missing reaching definition');
  }
  function load(at, base, width) {
    let pc;
    for (let h = 0; h < width; ++h) {
      const x = producer(at,base+h);
      need(x.v.op === (width === 4 ? LD4 : LD1) && x.offset === h &&
           (!h || x.v.pc === pc), 'load word mismatch');
      pc = x.v.pc;
    }
    return pc;
  }
  function operands(at, v) {
    if (!sources.has(at)) {
      // Keep the word adjacent to the metadata and the explicit scale
      // separate. The differential probes vary their origins independently.
      sources.set(at, [v.pc, load(at,v.a,4), load(at,v.b,4), load(at,v.m,1),
                       load(at,v.m+1,1), load(at,v.s,1)]);
    }
    return sources.get(at);
  }
  for (const [pos, store] of trace.entries()) {
    if (store.op !== 'STG.E') continue;
    const chain = [];
    let from = pos, src = store.src, h;
    for (;;) {
      const {at,v,offset} = producer(from,src);
      const bit = 1 << offset;
      need(!(used[at] & bit), 'output word consumed twice');
      used[at] |= bit;
      if (v.op === 'CS2R') {
        need(main && chain.length === n, 'unexpected initialized word');
        break;
      }
      need(v.op === OMMA && chain.length < n, 'expected matrix result');
      if (!chain.length) h = offset;
      need(h === offset && h === rows.length%4, 'output component');
      const item = operands(at,v);
      if (chain.length) need(item.slice(1).every((p,j) => p === chain[0][j+1]), 'changed inputs');
      chain.push(item);
      if (v.c === null) {
        need(!main && chain.length === n, 'unexpected zero accumulator');
        break;
      }
      src = v.c + offset;
      from = at;
    }
    if (main) need(chain.slice(16).every((x,i) => x[0] === chain[i][0]), 'loop recurrence');
    if (h) need(chain.every((x,i) => x === rows[rows.length-h][1][i]), 'fragment split');
    rows.push([h,chain]);
  }
  need(rows.length === 96 && sources.size === 24*n, 'store or chain count');
  for (const [i,v] of trace.entries()) {
    if (v.op === OMMA) need(used[i] === 15, 'unused result');
    if (v.op === 'CS2R') need(used[i] === 3, 'unused initialization');
  }
  return rows;
}

function profile(lines, rows) {
  // Work backwards through the store ordinals. The forward check validates
  // the ordinal-to-fragment association from the actual store address.
  const events = rows.filter(([h]) => !h).flatMap(([,hist],j) =>
    hist.slice(-16).map(([pc, ...loads]) => ({pc, j, loads}))).sort((x,y) => y.pc-x.pc);
  need(events.length === 384 && new Set(events.map(e => e.pc)).size === 384,'PC coverage');
  const adjacent = Array(5).fill(0), gaps = Array.from({length:24},() => []);
  let scale = 0, b = 0, matched = 0;
  for (const [i,{pc,j,loads}] of events.entries()) {
    const next = events[(i+383)%384];
    loads.forEach((p,k) => adjacent[k] += Number(p === next.loads[k]));
    let gap = 1;
    while (events[(i+gap)%384].j !== j) ++gap;
    gaps[j].push(gap);
    const args = lines[pc].split(',');
    if (args[5].includes('.reuse')) {
      ++scale;
      if (loads[4] === next.loads[4]) ++matched;
    }
    if (args[2].includes('.reuse')) ++b;
    need((lines[pc].match(/\.reuse/g)||[]).length ===
      Number(args[5].includes('.reuse')) + Number(args[2].includes('.reuse')), 'hint field');
  }
  const hot = [], panels = [];
  let maxOther = 0;
  for (let p=0; p<3; ++p) {
    let short = 0, count = 0, longest = 0;
    for (let j=p*8; j<p*8+8; ++j) {
      const hits = gaps[j].filter(g => g <= 4).length;
      const max = Math.max(...gaps[j]);
      longest = Math.max(longest, max);
      if (hits) {
        hot.push([j,hits,max]);
        short += hits;
        ++count;
      } else maxOther = Math.max(maxOther,max);
    }
    panels.push({short_edges:short, affected_chains:count, longest});
  }
  return {scale_reuse_flags:scale, B_reuse_flags:b, adjacent_same_A_B_meta_sa_sb:adjacent,
    fragment_short_count_max:hot, max_other:maxOther, flagged_same_next:matched, panels};
}

function signatures(lines, rows) {
  const seq = rows.filter(([h]) => !h).flatMap(([,hist],j) =>
      hist.slice(0,16).map(([pc]) => [pc,j])).sort(([a],[b]) => a-b);
  const prev = new Map();
  for (const [index,[,j]] of seq.entries()) prev.set(j,index-384);
  const out = {slot:[], distance:[], panel:[], row:[], column:[],
               scale_hint:[], cd:[], move:[]};
  seq.forEach(([pc,j],i) => {
    const v = decode(lines[pc],pc);
    out.slot.push(pc);
    out.distance.push(i-prev.get(j));
    prev.set(j,i);
    out.panel.push(Math.floor(j/8));
    out.row.push(Math.floor(j/4));
    out.column.push(Math.floor(j/8)*4+j%4);
    out.scale_hint.push(Number(lines[pc].includes('.reuse, URZ')));
    out.cd.push([v.c,v.d]);
    out.move.push(Number(v.c!==v.d));
  });
  return out;
}

try {
  const input = JSON.parse(readFileSync(0, 'utf8')), result = {};
  const tags = Object.keys(input);
  const paired = tags.includes('row');
  need(paired ? tags.length === 2 && tags.includes('weave') :
    tags.length > 0 && tags.every(k => Object.hasOwn(markers,k)), 'case labels');
  let signature;
  for (const tag of tags) {
    if (!paired) signature = undefined;
    const spans = paths(input[tag], tag);
    result[tag] = {};
    for (const mode of ['layout','main']) {
      const rows = reverse(spans[mode], mode === 'main');
      const keys = rows.filter(([h]) => !h).map(([,chain]) => chain[0].slice(1));
      const labels = JSON.stringify(keys);
      if (!signature) signature = labels;
      need(labels === signature && new Set(keys.map(x => x[0]+','+x[1])).size === 24,
           'inconsistent input routes');
      result[tag][mode] = rows;
      if (mode === 'main') {
        result[tag].profile = profile(input[tag],rows);
        if (!paired) result[tag].signatures = signatures(input[tag],rows);
      }
    }
  }
  process.stdout.write(JSON.stringify(result)+'\n');
} catch (error) {
  console.error('reverse: '+error.message);
  process.exitCode = 1;
}
