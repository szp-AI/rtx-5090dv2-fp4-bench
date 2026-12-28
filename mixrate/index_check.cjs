// CPU-only model: node index_check.cjs [RELEASE]. RELEASE contains r60 and r61.
// Verify the K64 split against the generated c8x64 source, not a running
// kernel. This cannot certify PTX packing, SASS scheduling or device results.
'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {createHash} = require('node:crypto');

const sha = x => createHash('sha256').update(x).digest('hex');
const words = 510 * 128 * 64;

function reference(root) {
  const o4 = readFileSync(join(root, 'r60', 'O4.cu'));
  const receipt = readFileSync(join(root, 'r61', 'host.json'));
  assert.equal(sha(o4), '193a4fef3fa671648e05726fcc84f30a6bc038e60a6a55689a670416f4f0ca2b');
  assert.equal(sha(receipt), 'acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96');
  const doc = JSON.parse(receipt), arm = doc.arms.c8x64;
  assert.equal(doc.device_run, false);
  assert.deepEqual(arm.case, [8, 64, '0321']);
  assert.deepEqual([arm.grid, arm.nt], [1020, 256]);
  assert.deepEqual(doc.inputs.ownership.find(r => r.warps === 8),
    {warps: 8, blocks: 1020, words, order: arm.case[2], copies_per_word: 1});

  // O4 is a template. Reconstruct the paired c8x64 expansion and check
  // its source hash before reusing its fragment coordinates.
  const src = o4.toString('ascii');
  const calls = [...src.matchAll(/^ +op\(acc\[(\d)\],a0_(\d),b0_(\d),m(\d),s,s\);$/gm)];
  assert.equal(calls.map(m => m[1]).join(''), '0213');
  const fragments = [...arm.case[2]].map(Number);
  const ordered = fragments.map(j => {
    const m = calls.find(r => Number(r[1]) === j);
    assert.deepEqual(m.slice(2).map(Number), [j >> 1, j & 1, j >> 1]);
    return m[0];
  }).join('\n');
  const generated = src.replace('__launch_bounds__(128)', '__launch_bounds__(256,6)')
    .replace('blockDim.x!=128', 'blockDim.x!=256').replace('gridDim.x!=8160', 'gridDim.x!=1020')
    .replace('n!=8192', 'n!=32768').replace('blockIdx.x/4', 'blockIdx.x/2')
    .replace('(blockIdx.x%4)*4+w', '(blockIdx.x%2)*8+w')
    .replace(/        #pragma unroll 32[\s\S]*?\n        }/,
      '        if(n==1){\n' + (ordered + '\n').repeat(2) + '        }else{\n' +
      '        #pragma unroll 64\n        for(unsigned k=0;k<65536u;k++){\n' +
      ordered + '\n        }\n        }');
  assert.equal(sha(generated), arm.source);
  return {grid: arm.grid, nt: arm.nt, fragments, planes: [1, 2],
          tileBlocks: 2, warpStep: 8, panelStride: 1536, bStart: 8,
          metaStride: 9, outStride: 8192, flipHalf: 0, pairCount: 65536};
}

// Check the concrete source expressions used by the model. The nine input
// scale fields and actual K64 values require the separate numerical checks.
function candidate(source, g) {
  const src = source.replace(/\/\/[^\n]*/g, '').replace(/^\s*#pragma.*$/gm, '').replace(/\s/g, '');
  const expressions = [
    'if(blockDim.x!=256||blockDim.y!=1||blockDim.z!=1||gridDim.x!=1020||gridDim.y!=1||gridDim.z!=1||(n!=1&&n!=32768))return;',
    'tile=blockIdx.x/2,wi=(blockIdx.x%2)*8+threadIdx.x/32,l=threadIdx.x%32;',
    'row=(wi/4)*2,col=(wi%4)*2;',
    'panels+=tile*3*16*32;desc+=tile*9;out+=tile*8192;',
    'constUs=desc[8];if(s!=0x7e7e7e7eU&&(n!=1||s!=0x7f7f7f7fU))return;',
    'constfloatfactor=(s==0x7e7e7e7eU)?0.25f:1.0f;',
    'for(inth=0;h<2;++h){for(inti=0;i<2;++i){a[h][i]=panels[((h+1)*16+row+i)*32+l];' +
      'b[h][i]=panels[((h+1)*16+8+col+i)*32+l];}}',
    'if(n==1)accumulate<2,1+PLANES>(total,a,b,desc[row],desc[row+1]);' +
      'elseaccumulate<65536,16*(1+PLANES)>(total,a,b,desc[row],desc[row+1]);',
    'for(intbase=0;base<count;base+=chunk){Fragc[1+PLANES][4]={};' +
      'for(intk=0;k<chunk;++k){for(inth=0;h<2;++h){Frag*v=c[h*PLANES];',
    'expand(x,c[0][j]);ifconstexpr(PLANES)expand(y,c[1][j]);',
    'for(intk=0;k<4;++k){ifconstexpr(PLANES)total[j][k]+=x[k]+y[k];elsetotal[j][k]+=x[k];}',
    'mov.b32{lo,hi},%2;', 'cvt.f32.f16%0,lo;cvt.f32.f16%1,hi;',
    '"=f"(z[2*i]),"=f"(z[2*i+1]):"r"(f.u[i])',
    'for(intj=0;j<4;++j){intr=16*(row+j/2)+l/4,c=8*(col+j%2)+2*(l%4);' +
      'for(intk=0;k<4;++k)out[(r+8*(k/2))*64+c+k%2]=total[j][k]*factor;'
  ];
  for (const expr of expressions) assert(src.includes(expr), expr);
  const routes = [...src.matchAll(/step\(v\[(\d)\],a\[h\]\[(\d)\],b\[h\]\[(\d)\],m(\d)\);/g)];
  assert.equal(src.split('step(v[').length - 1, 4);
  assert.deepEqual(routes.map(m => m.slice(1).map(Number)),
    g.fragments.map(j => [j, j >> 1, j & 1, j >> 1]));
  assert.equal(src.split('m16n8k64.row.col.kind::f8f6f4.').length - 1, 2);
  for (const t of ['f16', 'f32']) assert(src.includes(t + '.e2m1.e2m1.' + t + '{'));
}

function layout(g) {
  assert.deepEqual(g.fragments, [0, 3, 2, 1]);
  const written = new Uint8Array(words);
  const loads = new Uint8Array(510 * 1536);
  let outputs = 0;
  for (let b = 0; b < g.grid; ++b) {
    const tile = Math.floor(b / g.tileBlocks);
    for (let t = 0; t < g.nt; ++t) {
      const wi = (b % 2) * g.warpStep + (t >> 5), l = t & 31;
      const row = (wi >> 2) * 2, col = (wi & 3) * 2;
      const base = tile * g.panelStride + l, desc = tile * g.metaStride;
      // Simulate two A and two B uint4 loads per plane per lane. Each
      // register serves two fragments. Input reuse is intentional.
      const a = [], v = [];
      for (const plane of g.planes) {
        const p = base + plane * 512;
        for (let k = 0; k < 2; ++k) {
          a.push(p + 32 * (row + k));
          v.push(p + 32 * (g.bStart + col + k));
        }
      }
      for (let i = 0; i < 4; ++i) {
        ++loads[a[i]];
        ++loads[v[i]];
      }
      for (const j of g.fragments) {
        const r = 16 * (row + (j >> 1)) + (l >> 2);
        const c = 8 * (col + (j & 1)) + 2 * (l & 3);
        for (let h = 0; h < 4; ++h) {
          const address = tile * g.outStride + (r + 8 * (h >> 1)) * 64 + c + (h & 1);
          assert.equal(written[address], 0);
          written[address] = 1;
          ++outputs;

          // Invert the flat FP32 word independently, including which of
          // the two registers and low/high half supplied its value.
          const panel = address >> 13, y = (address >> 6) & 127, x = address & 63;
          const lane = 4 * (y & 7) + ((x & 7) >> 1);
          assert.equal(address >> 12, b);
          assert.equal(32 * (((y >> 5) & 1) * 4 + (x >> 4)) + lane, t);
          assert.equal(((y >> 4) & 1) * 2 + ((x >> 3) & 1), j);
          assert.equal(((y >> 3) & 1) * 2 + (x & 1), h ^ g.flipHalf);
          if (h) continue; // Same fragment and operand rows for all four outputs.
          assert.equal(desc + row + (j >> 1), panel * 9 + (y >> 4));
          assert.equal(desc + 8, panel * 9 + 8);
          for (let k = 0; k < 2; ++k) {
            const slice = (3 * panel + k + 1) * 16;
            assert.equal(a[2 * k + (j >> 1)], (slice + (y >> 4)) * 32 + lane);
            assert.equal(v[2 * k + (j & 1)], (slice + 8 + (x >> 3)) * 32 + lane);
          }
        }
      }
    }
  }
  assert.equal(outputs, words);
  assert.equal(written.indexOf(0), -1);
  for (let i = 0; i < loads.length; ++i) {
    // Plane zero is K128. Each K64 uint4 serves four warp rows or columns.
    assert.equal(loads[i], i % 1536 < 512 ? 0 : 4);
  }
  return {words: outputs, unique_k64_uint4: 510 * 2 * 512, loads_per_uint4: 4};
}

function volume(g) {
  const qmma = g.grid * (g.nt / 32) * g.fragments.length * g.planes.length * g.pairCount;
  const perInstruction = 2 * 16 * 8 * 64;
  const ops = qmma * perInstruction;
  assert.equal(ops, words * 2 * 128 * 2 * 32768);
  const target = 3352 * 1000; // Logical sparse operations per ns, all 170 SMs.
  return {qmma, ops, max_ns_at_3352: Math.floor(ops / target),
          required_qmma_per_ns_per_sm: target / (170 * perInstruction)};
}

function main() {
  assert(process.argv.length <= 3);
  const g = reference(process.argv[2] || join(__dirname, '..'));
  const src = readFileSync(join(__dirname, 'split.cu'), 'ascii');
  candidate(src, g);
  const edits = [
    ['a[h][1],b[h][1]', 'a[h][1],b[h][0]'], ['{lo,hi}', '{hi,lo}'],
    ['(h+1)*16', '1*16'], ['desc[row+1]', 'desc[row]'],
    ['0.25f', '0.5f'], ['0x7f7f7f7fU', '0x7e7e7e7eU']
  ];
  for (const [a, b] of edits) assert.throws(() => candidate(src.replace(a, b), g), assert.AssertionError);
  const result = {...layout(g), ...volume(g)};
  const variants = [
    {fragments: [0, 2, 1, 3]}, {tileBlocks: 4}, {warpStep: 4}, {bStart: 7},
    {planes: [0, 2]}, {planes: [1, 1]}, {planes: [2, 1]}, {panelStride: 1024},
    {metaStride: 8}, {outStride: 4096}, {flipHalf: 1}, {nt: 255}, {grid: 1019}
  ];
  for (const delta of variants) assert.throws(() => layout({...g, ...delta}), assert.AssertionError);
  assert.throws(() => volume({...g, pairCount: 32768}), assert.AssertionError);
  console.log(JSON.stringify({device_run: false, grid: g.grid, nt: g.nt,
    order: g.fragments.join(''), ...result, mutations_rejected: variants.length + 1 + edits.length}));
}
main();
