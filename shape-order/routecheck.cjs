'use strict';

// Verify only the six emitted CUDA forms. No compiler, source evaluation or GPU.
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');
const sha = x => createHash('sha256').update(x).digest('hex');
const tags = ['r4', 's4', 'r2', 's2', 'r8', 's8'];
const panels = 510, words = panels*128*64;

// R61 q0.cu, before the lane declaration and after the last matrix call.
// Restore the original width of four when comparing the store loop.
const head = 'c9c7286f1748a8aca631a58e0d1b0a8dfaf99de98e721e343be4b69388ff8406';
const tail = '4b2b6f53c8598b34d24822dbcbafd865d5045772c5bab6297148e9638892f83c';

function decode(src) {
  const begin = src.indexOf('    const int l=');
  assert.equal(sha(src.slice(0, begin)), head, 'R61 instruction, ABI and bounds');
  const lines = src.slice(begin).split('\n');
  function next(re) {
    const m = re.exec(lines.shift());
    assert(m, 'unexpected CUDA statement');
    return m.slice(1).map(Number);
  }
  const [div, height, mod, width] = next(/^    const int l=threadIdx\.x%32, w=threadIdx\.x\/32, row=\(w\/([124])\)\*([248]),col=\(w%([124])\)\*([248]);$/);
  assert.equal(lines.shift(), '    panels+=blockIdx.x*3*16*32; desc+=blockIdx.x*9; out+=blockIdx.x*8192;');
  const sizes = next(/^    Q a\[([248])\],b\[([248])\]; u m\[([248])\],s=desc\[8\];$/);
  assert.deepEqual(sizes, [height, width, height]);
  assert.equal(lines.shift(), '    #pragma unroll');
  assert.deepEqual(next(/^    for\(int j=0;j<([248]);j\+\+\)\{$/), [height]);
  assert.deepEqual(lines.splice(0, 4), [
    '        m[j]=desc[row+j];', '        a[j]=panels[(row+j)*32+l];',
    '    }', '    #pragma unroll'
  ]);
  assert.deepEqual(next(/^    for\(int j=0;j<([248]);j\+\+\)b\[j\]=panels\[\(8\+col\+j\)\*32\+l\];$/), [width]);
  assert.deepEqual(lines.splice(0, 3), [
    '    float acc[16][4]={};', '    #pragma unroll 16', '    for(int k=0;k<2*n;k++){'
  ]);
  const calls = Array.from({length: 16}, () =>
    next(/^    op\(acc\[(0|[1-9]|1[0-5])\],a\[([0-7])\],b\[([0-7])\],m\[([0-7])\],s,s\);$/));
  const stores = lines.join('\n');
  assert(stores.includes('row+j/'+width) && stores.includes('col+j%'+width));
  assert.equal(sha(stores.replace('row+j/'+width, 'row+j/4').replace('col+j%'+width, 'col+j%4')),
               tail, 'R61 output loop');
  return {div, height, mod, width, calls};
}

function check(tag, src) {
  const {div, height, mod, width, calls} = decode(src);
  const h = Number(tag[1]), w = 16/h, snake = tag[0] === 's';
  assert.deepEqual([height, width], [h, w]);
  // R38 DV2-Next/prepare.py:plan emits each half in this order. R61 repeats
  // the same K128 plane twice per n. It does not read two distinct panels.
  for (const [slot, [acc, i, j, m]] of calls.entries()) {
    assert(i < h && j < w && m === i && acc === i*w+j, 'operands or destination');
    const rank = i*w + (snake && (i & 1) ? w-1-j : j);
    assert.equal(slot, rank, 'R38 issue order');
  }

  // Reconstruct global coordinates from each scalar store and invert them
  // to get an independent expected warp, lane, accumulator and A/B fragments.
  const seen = new Uint8Array(words);
  for (let block = 0; block < panels; block++) {
    for (let thread = 0; thread < 128; thread++) {
      const lane = thread % 32, warp = Math.floor(thread/32);
      const row = Math.floor(warp/div)*height, col = (warp%mod)*width;
      for (const [acc, i, j, m] of calls) {
        const a = block*1536 + (row+i)*32 + lane;
        const b = block*1536 + (8+col+j)*32 + lane;
        const meta = block*9 + row+m, scale = block*9 + 8;
        for (let v = 0; v < 4; v++) {
          const y = 16*(row+Math.floor(acc/width)) + (lane>>2) + 8*(v>>1);
          const x = 8*(col+acc%width) + 2*(lane%4) + v%2;
          const address = block*8192 + y*64 + x;
          assert(y < 128 && x < 64 && seen[address]++ === 0, 'output overlap or bounds');
          const panel = address >> 13, r = (address >> 10) & 7, c = (address >> 3) & 7;
          const owner = Math.floor(r/h)*(8/w) + Math.floor(c/w);
          const l = ((address>>6)&7)*4 + ((address>>1)&3);
          assert(owner === warp && l === lane && acc === (r%h)*w+c%w
                 && v === ((address>>8)&2)+(address&1), 'scalar route');
          assert(a === (48*panel+r)*32+l && b === (48*panel+8+c)*32+l
                 && meta === panel*9+r && scale === panel*9+8, 'input route');
        }
      }
    }
  }
  assert(seen.every(n => n === 1), 'missing output');
  return {order: (snake ? 'snake' : 'rows')+h, warp_shape: [16*h, 8*w],
          words: seen.length, issue: calls.map(row => row[0])};
}

function mutations(src) {
  const tests = [
    ['m16n8k128', 'm16n8k64'], ['w/1', 'w/2'], ['blockIdx.x*9', 'blockIdx.x*8'],
    ['s=desc[8]', 's=desc[7]'], ['(row+j)*32+l', '(16+row+j)*32+l'],
    ['k<2*n', 'k<n'], ['acc[15],a[1]', 'acc[14],a[1]'],
    ['a[1],b[7]', 'a[0],b[7]'], ['b[7],m[1]', 'b[6],m[1]'],
    ['b[7],m[1]', 'b[7],m[0]'], ['col+j%8', 'col+j%4'], ['+c+h%2', '+c+h/2'],
    [/^(    op\(acc\[0\].*)\n(    op\(acc\[1\].*)$/m, '$2\n$1']
  ];
  for (const [from, to] of tests) {
    const changed = src.replace(from, to);
    assert.notEqual(changed, src);
    assert.throws(() => check('s2', changed), assert.AssertionError);
  }
  return tests.length;
}

assert.equal(process.argv.length, 3, 'node routecheck.cjs DIR');
const results = {};
let rejected = 0;
for (const tag of tags) {
  const src = readFileSync(join(process.argv[2], tag+'.cu'), 'utf8').replace(/\r\n/g, '\n');
  results[tag] = check(tag, src);
  if (tag === 's2') rejected = mutations(src);
}
const ops = {};
for (const n of [1, 16384, 32768]) {
  const issues = panels*4*16*2*n;
  ops[n] = issues*16*8*128*2;
  assert.equal(ops[n], words*2*n*128*2);
}
assert.equal(ops[32768], 70093866270720);
console.log(JSON.stringify({source_only: true, results, ops, rejected}));
