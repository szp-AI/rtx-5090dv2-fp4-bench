'use strict';
// node cross_hash.cjs LEFT RIGHT
// LEFT contains the R62 manifests, RIGHT the validation-20261228 manifests.
// Parent directories are accepted as well. Only the six pinned files are
// read. This compares recorded hashes, without compiling or loading kernels.
const assert = require('node:assert/strict');
const {existsSync, readFileSync} = require('node:fs');
const {join} = require('node:path');
const {createHash} = require('node:crypto');

const pins = {
  'stream_plan.json': '026b48198432649d820859fcbca4f4bd1d1a1bf397c47959773ce3c47bddd170',
  'compilations.json': '7e7a1838c266c684ab990fbae19b3226fd695ae3af7674a027a2e86d5b8fbd38',
  'targets.json': '36ea5dcbfd24406162c7a721f0c6d2248d7357beec8a7c4c3f9078d59db5a567',
  'twelve_build.json': '29b4f71c0069994f9a51357493db61c67693fa5cc74fbfbd29125cdebd9ae99a',
  'twelve_plan.json': 'd3083a1dbf969cc5ae5bf4fca3a51b8938044e5045a08b1ef0073b197571eed7',
  'twelve_inputs.json': '99031a3d6ec6795ac2045adcf32edb6d2e0368ea527fd04f08133d2b7f436e0e',
};
function read(dir, file) {
  const data = readFileSync(join(dir,file));
  assert.equal(createHash('sha256').update(data).digest('hex'), pins[file], file);
  return JSON.parse(data.toString('utf8'));
}
function digest(x) {
  assert.match(x, /^[a-f0-9]{64}$/);
  return x;
}
const distinct = a => new Set(a).size;
function overlap(a, b) {
  const s = new Set(b);
  return Array.from(new Set(a)).filter(x => s.has(x)).length;
}
function sameSet(a, b) {
  assert.equal(a.length, distinct(a));
  assert.equal(b.length, distinct(b));
  assert.deepEqual([...a].sort(), [...b].sort());
}
function cells(rows, field) {
  const byHash = new Map();
  for (const row of rows) {
    if (!byHash.has(row[field])) byHash.set(row[field], []);
    byHash.get(row[field]).push(row.tag);
  }
  return [...byHash.values()].filter(names => names.length > 1);
}
function compare(a, b) {
  const result = {rows:[a.length,b.length]};
  for (const key of ['source','ptx','image']) {
    const l = a.map(row => digest(row[key])), r = b.map(row => digest(row[key]));
    result[key] = {left:distinct(l), right:distinct(r), shared:overlap(l,r),
                   union:distinct(l.concat(r)), leftAliases:cells(a,key), rightAliases:cells(b,key)};
  }
  return result;
}

function builds(left, right) {
  const compiled = read(left,'compilations.json'), targets = read(left,'targets.json');
  const build = read(right,'twelve_build.json'), plan = read(right,'twelve_plan.json');
  assert.equal(targets.compiled_sha, pins['compilations.json']);
  for (const file of ['twelve_build.json','twelve_inputs.json','stream_plan.json'])
    assert.equal(plan.dependencies[file], pins[file]);
  assert.deepEqual([targets.device_run, build.gpu_measured, plan.device_run], [false,false,false]);
  assert.equal(targets.shape.fragments, 12);
  assert.equal(targets.shape.warps, 2720);
  assert.equal(targets.shape.outputs, build.words);
  assert.equal(targets.shape.logical_ops, build.ops);
  assert.equal(build.words, 2720*12*16*8);
  assert.equal(build.ops, build.words*65536*128*2);

  const a = compiled.map(row => {
    const [w,order,pattern,u] = row.case;
    assert([4,8,16].includes(w) && ['together','alternate'].includes(order));
    assert(['0132','0321'].includes(pattern) && [4,8,16,32].includes(u));
    assert.equal(row.loops.length, 1);
    assert.equal(row.loops[0].mma, 12*u);
    return {tag:'p'+w+order[0]+pattern+'u'+u, u, image:row.cubin_sha256,
            ptx:row.ptx_sha256, source:row.unit_sha256, reg:row.registers, spec:row.case};
  });
  const b = Object.entries(build.cases).map(([tag,row]) => {
    const {w,m,o,u} = row.plan;
    assert([4,8,16].includes(w) && [16,32,64].includes(u));
    assert(['h','s','v'].includes(m) && ['g','i','z'].includes(o));
    assert.equal(tag,'t'+m+o+w+'u'+u);
    assert.equal(row.nt, w*32);
    assert.equal(row.grid*w, targets.shape.warps);
    assert.equal(row.loop.mma, 12*u);
    return {tag,u,image:row.image,ptx:row.ptx,source:row.source};
  });
  assert.equal(a.length, 48);
  assert.equal(distinct(a.map(x=>x.tag)), 48);
  assert.equal(b.length, 81);
  const pickedA = a.filter(x => Object.hasOwn(targets.arms,x.tag));
  const pickedB = b.filter(x => build.selected.includes(x.tag));
  sameSet(Object.keys(targets.arms), ['q0', ...pickedA.map(x=>x.tag)]);
  sameSet([...new Set(targets.schedule.filter(r=>r[0]==='screen').map(r=>r[3]))],
          Object.keys(targets.arms));
  sameSet(plan.tags, ['q0', ...build.selected]);
  sameSet(build.selected, pickedB.map(x=>x.tag));
  sameSet(pickedA.map(x=>x.tag), a.filter(x=>x.u===32).map(x=>x.tag));
  sameSet(build.selected, b.filter(x=>x.u===64).map(x=>x.tag));
  for (const r of pickedA) {
    const v = targets.arms[r.tag];
    assert.deepEqual([v.case,v.source,v.ptx,v.image,v.reg], [r.spec,r.source,r.ptx,r.image,r.reg]);
    assert.equal(v.nt, r.spec[0]*32);
    assert.equal(v.grid*r.spec[0], targets.shape.warps);
  }
  assert(!Object.hasOwn(build.cases,'q0'));
  const q0 = digest(targets.arms.q0.image);
  assert.deepEqual(read(right,'stream_plan.json').arms.q0, targets.arms.q0);
  return {
    builds:compare(a,b), selected:compare(pickedA,pickedB),
    q0:{leftInCandidateImages:a.concat(b).some(x=>x.image===q0),
        rightListed:plan.tags.includes('q0'), samePinnedArm:true},
    inputs:inputs([targets.inputs, ...readInputs(right)]),
  };
}

function readInputs(right) {
  const doc = read(right,'twelve_inputs.json');
  return [doc.screen,doc.test];
}
function inputs(sets) {
  const labels = ['r62','screen','test'];
  const rows = sets.map((v,j) => {
    assert.equal(v.device_run,false);
    assert.equal(v.seeds.length, [11,9,9][j]);
    assert.equal(v.samples.length,v.seeds.length);
    return v.samples.map((s,i) => {
      assert.deepEqual([s.rounds,s.words,s.errors], [i ? 32768 : 1,4177920,0]);
      assert.equal(s.input_sha256.length,2);
      const [panel,desc] = s.input_sha256.map(digest);
      assert.match(v.seeds[i], /^\d+$/);
      return {tag:labels[j]+'/'+i, seed:v.seeds[i], panel, desc, pair:panel+desc,
              output:digest(s.output_sha256)};
    });
  });
  const result = {labels, rows:rows.map(group=>group.length)};
  for (const key of ['seed','panel','desc','pair','output']) {
    const [a,b,c] = rows.map(group => group.map(r=>r[key]));
    result[key] = {unique:[a,b,c].map(distinct), union:distinct([...a,...b,...c]),
                   r62_screen:overlap(a,b), r62_test:overlap(a,c), screen_test:overlap(b,c),
                   duplicates:cells(rows.flat(),key)};
  }
  return result;
}

if (process.argv.length !== 4) throw Error('usage: node cross_hash.cjs LEFT RIGHT');
const [l,r] = process.argv.slice(2);
const left = existsSync(join(l,'compilations.json')) ? l : join(l,'r62');
const right = existsSync(join(r,'twelve_build.json')) ? r : join(r,'validation-20261228');
console.log(JSON.stringify(builds(left,right)));
