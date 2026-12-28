'use strict';
// node path_check.cjs < listings.json
// stdin: a single JSON object mapping the 12 selected R62 tags to cuobjdump
// --dump-sass strings. This traces control flow for the pinned orbit images
// and a valid launch geometry. It does not model issue timing or run CUDA.
const {readFileSync} = require('node:fs');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');
const OMMA = 'OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X ';
const tags = [];
for (const warps of [4,8,16]) for (const mode of ['a','t'])
  tags.push('p'+warps+mode+'0132u32', 'p'+warps+mode+'0321u32');

function parse(source) {
  assert.equal(typeof source, 'string');
  const lines = source.split(/\r?\n/).map(s => s.trim());
  assert(lines.some(line => /^\.target\s+sm_120a$/.test(line)));
  assert.deepEqual(lines.filter(l => /^Function\s*:/.test(l)), ['Function : orbit']);
  const code = lines.filter(l => l.startsWith('/*'));
  assert.equal(code.length, 1200);
  const rows = [];
  for (let j=0; j<code.length; j+=2) {
    const a = /^\/\*([0-9a-f]{4})\*\/\s*(.+?)\s*;\s*\/\*\s*(0x[0-9a-f]{16})\s*\*\/$/.exec(code[j]);
    const b = /^\/\*\s*(0x[0-9a-f]{16})\s*\*\/$/.exec(code[j+1]);
    assert(a && b && parseInt(a[1],16) === rows.length*16);
    rows.push({op:a[2].replace(/\s+/g,' '), lo:a[3], hi:b[1]});
  }
  return rows;
}

function inspect(rows, warps) {
  const at = pc => rows[pc/16];
  const expect = (pc,op) => assert.equal(at(pc).op, op);
  const low = pc => BigInt(at(pc).lo);
  // Check both the launch geometry and the scalar argument after three pointers.
  const dim = [[0x10,0,0x360,0x70,32*warps], [0x20,2,0x364,0x60,1],
               [0x30,3,0x368,0x90,1], [0x40,4,0x370,0xa0,2720/warps],
               [0x50,5,0x374,0xb0,1], [0x80,2,0x378,0xc0,1]];
  for (const [pc,r,offset,cmp,limit] of dim) {
    expect(pc,'LDC R'+r+', c[0x0][0x'+offset.toString(16)+']');
    const first = cmp === 0x60;
    expect(cmp, 'ISETP.NE.U32.'+(first?'AND':'OR')+' P0, PT, R'+r+', 0x'+
           limit.toString(16)+', '+(first?'PT':'P0'));
  }
  expect(0xd0,'@P0 EXIT');
  expect(0xe0,'LDC R57, c[0x0][0x398]');
  assert.equal((low(0xe0)>>16n)&255n, 57n);
  assert.equal(low(0xe0)>>38n, 0x398n);
  for (const [pc,k] of [[0xf0,32768],[0x110,1],[0x220,1]]) {
    expect(pc,'ISETP.NE.U32.AND P0, PT, R57, 0x'+k.toString(16)+', PT');
    assert.equal((low(pc)>>24n)&255n, 57n);
    assert.equal(low(pc)>>32n, BigInt(k));
  }
  expect(0x120,'@P0 EXIT');
  expect(0x8a0,'UMOV UR4, URZ');
  expect(0x8f0,'UIADD3 UR4, UPT, UPT, UR4, 0x20, URZ');
  expect(0x900,'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT');
  expect(0x24d0,'EXIT');
  const branches = [[0x100,'@!P0 BRA',0x130],[0x530,'@P0 BRA',0x720],
                    [0x710,'BRA',0x2130],[0x2120,'BRA.U UP0,',0x8b0],[0x24e0,'BRA',0x24e0]];
  for (const [pc,op,target] of branches) {
    expect(pc,op+' 0x'+target.toString(16));
    const bits = low(pc);
    const delta = (BigInt.asIntN(32,bits>>32n)&~3n)*256n + ((bits>>16n)&255n)*4n;
    assert.equal(pc+16+Number(delta), target);
  }
  // Exclude extra branches and changes to the values controlling these edges.
  const locations = regex => rows.flatMap(({op},j)=>regex.test(op)?[16*j]:[]);
  assert.deepEqual(locations(/\b(?:BRA|BRX|JMP|JMX|CALL|RET|EXIT|BREAK|BRK|KILL)\b/),
                   [0xd0,0x100,0x120,0x530,0x710,0x2120,0x24d0,0x24e0]);
  assert.deepEqual(locations(/\bP0\b/),[0x60,0x70,0x90,0xa0,0xb0,0xc0,0xd0,0xf0,
                                             0x100,0x110,0x120,0x220,0x530]);
  assert.deepEqual(locations(/\bR57\b/).filter(pc=>pc<=0x220),[0xe0,0xf0,0x110,0x220]);
  assert.deepEqual(locations(/\b(?:UR4|UP0)\b/),[0x8a0,0x8f0,0x900,0x2120]);
  assert.equal(locations(/^STG\./).length,48);
}

// The guard above has already established valid grid and block dimensions.
// Follow the verified scalar branch instructions, counting visits per PC.
function trace(rows, n) {
  let pc = 0, pred = false, up = false, counter = 0, mma = 0, slots = 0;
  const visits = new Uint32Array(rows.length);
  for (;;) {
    assert(pc <= 0x24d0 && ++slots <= 1000000);
    const j = pc/16;
    ++visits[j];
    if (rows[j].op.startsWith(OMMA)) ++mma;
    let next = pc+16;
    switch (pc) {
      case 0xf0: pred = n !== 32768; break;
      case 0x100: if (!pred) next=0x130; break;
      case 0x110: case 0x220: pred = n !== 1; break;
      case 0x120: if (pred) return {visits, mma, slots, exit:pc}; break;
      case 0x530: if (pred) next=0x720; break;
      case 0x710: next=0x2130; break;
      case 0x8a0: counter=0; break;
      case 0x8f0: counter+=32; break;
      case 0x900: up = counter !== 65536; break;
      case 0x2120: if (up) next=0x8b0; break;
      case 0x24d0: return {visits, mma, slots, exit:pc};
    }
    pc=next;
  }
}

function verify(input) {
  assert.deepEqual(Object.keys(input).sort(), [...tags].sort());
  const cases = new Map(), pin = createHash('sha256');
  for (const tag of [...tags].sort()) {
    const rows=parse(input[tag]);
    inspect(rows, Number(/^p(\d+)/.exec(tag)[1]));
    pin.update(tag+'\n');
    for (const r of rows) pin.update(r.lo+r.hi+'\n');
    const main = trace(rows,32768), layout = trace(rows,1);
    assert.equal(trace(rows,2).exit,0x120);
    assert.equal(main.exit,0x24d0);
    assert.equal(layout.exit,0x24d0);
    assert.equal(main.mma,384*2048);
    assert.equal(layout.mma,24);
    for (let pc=0x540;pc<0x720;pc+=16) {
      assert.equal(main.visits[pc/16],0);
      assert.equal(layout.visits[pc/16],1);
    }
    for (let pc=0x8b0;pc<=0x2120;pc+=16) {
      assert.equal(main.visits[pc/16],2048);
      assert.equal(layout.visits[pc/16],0);
    }
    cases.set(tag,{rows,main,layout});
  }
  let pairs=0, formal=0;
  for (let j=0;j<tags.length;j+=2) {
    const a=cases.get(tags[j]), b=cases.get(tags[j+1]);
    assert.deepEqual(a.main,b.main);
    assert.deepEqual(a.layout,b.layout);
    let highChanges=0;
    for (let i=0;i<a.rows.length;++i) {
      const x=a.rows[i], y=b.rows[i];
      if (16*i < 0x630 || 16*i > 0x6e0) {
        assert.deepEqual(x,y);
      } else {
        assert(x.op.startsWith(OMMA) && y.op.startsWith(OMMA));
        assert.notEqual(x.op,y.op);
        assert.notEqual(x.lo,y.lo);
        highChanges += x.hi!==y.hi;
        assert.equal(a.main.visits[i],0);
        assert.equal(a.layout.visits[i],1);
        // Adjacent pairs trade places; reuse hints belong to the instruction slot.
        assert.equal(x.op.replaceAll('.reuse',''), b.rows[i+(i%2?1:-1)].op.replaceAll('.reuse',''));
      }
    }
    assert.equal(highChanges,8);
    ++pairs;
    const path = z => z.rows.filter((r,i)=>z.main.visits[i]).map(r=>r.lo+r.hi);
    assert.deepEqual(path(a),path(b));
    ++formal;
  }
  // Bind the normalized instruction bytes, including unexecuted padding.
  assert.equal(pin.digest('hex'),'2ed182af47d6cbbc83088696661e8a22eb6a773aa308748bdc4e7a3b39cb7175');
  const {main,layout}=cases.get(tags[0]);
  return {pairs,formal,layouts:cases.size,slots:600,changed_per_pair:12,
          changed_low:12,changed_high:8,formal_omma_per_warp:main.mma,
          layout_omma_per_warp:layout.mma,formal_visited:main.visits.filter(Boolean).length,
          layout_visited:layout.visits.filter(Boolean).length};
}

try {
  console.log(JSON.stringify(verify(JSON.parse(readFileSync(0,'utf8').replace(/^\uFEFF/,'')))));
} catch (err) {
  // Never echo the raw input, even for parse errors.
  console.error('R62 path verification failed at '+(err.stack?.match(/path_check\.cjs:\d+/)?.[0] || 'input'));
  process.exitCode=1;
}
