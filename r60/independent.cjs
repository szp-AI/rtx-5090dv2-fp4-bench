// Numerical and combinatorial checks. No native libraries or kernels invoked.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const load=k=>JSON.parse(require('node:zlib').gunzipSync(fs.readFileSync(path.join(__dirname,k+'.json.gz'))));
const pm=load('issue'),plans=load('host'),groups=load('compiled'),prev=load('../r38/g1/wave01/waves');
const residues=[0,0,0,0];let issued=0;
assert.equal(pm.length,16);
for(const grid of pm)for(const [quarterCount,issuedCount] of grid){
  assert(Number.isSafeInteger(issuedCount)&&issuedCount>=0&&issuedCount===quarterCount);
  residues[issuedCount%4]++;issued+=issuedCount
}
assert.deepEqual(residues,[2581,1812,1857,1905]);assert.equal(issued,35712320745);
for(const [k,rows] of Object.entries(plans.pairs)){
  assert.equal(new Set(rows.map(v=>v[0])).size,236);
  const valid=rows.filter(v=>v[1][0]===1||v[2][0]===1);
  for(const v of valid)assert.equal(v[1][0],v[2][0]);
  assert.equal(valid.length,k==='T'?118:47);
}
assert.equal(Object.keys(plans.extra).length,36);
for(const z of ['TR','VR','RT','RV','EATR','EAVR']){
  const r=plans.extra[z]||plans.extra[z.split('').reverse().join('')];
  assert(r.every(q=>q[0]===2));
}
for(const z of ['EATY','EATIY','EATYViZ'])assert.deepEqual(plans.extra[z],[[1,2784],[1,2784]]);
const all=groups.flatMap(x=>x);
assert.deepEqual(groups.map(g=>g.length),[44,48,112,36]);
assert.equal(new Set(all.map(r=>r.cubin_sha256)).size,217);
assert.equal(new Set(all.map(r=>r.unit_sha256)).size,136);
const noSpill=r=>r.loads+r.stores+r.stack===0;
assert.equal(all.filter(noSpill).length,86);
for(const [idx,label] of ['O2','O4'].entries()){
  const ref=prev.images[label],cc=all.find(v=>v.cubin_sha256===ref.cubin_sha256);
  for(const k of ['unit_sha256','ptx_sha256','registers','options'])assert.deepEqual(ref[k],cc[k]);
  const b=cc.loops[0],w=ref.layout.grid*ref.layout.nt/32,n=ref.layout.rounds*2*(idx?4:2)/b.mma;
  assert.equal(b.mma,128);
  assert.equal(w*n*b.mma,2139095040);
  assert.equal(w*n*b.pads,[1086259200,33423360][idx]);
  const counts=prev.ranges.occupancy.raw.filter(x=>x.name.split('_')[1]===label).map(x=>4*x.counters[4]);
  assert.deepEqual(counts,[[3281739670,3281723466],[2277040390,2277059578]][idx]);
  const timing=prev.rows.filter(r=>r.phase==='screen'&&r.tag===label);
  assert.deepEqual(timing.map(r=>r.key),['11','11','21','21']);
  assert.equal(timing.reduce((v,r)=>v+r.wall_ns,0),[492976400,495606900][idx])
}
let pixels=0;
for(const k of [510,2040]){
  const eligible=(k===510?groups[3]:groups[1].concat(groups[2])).filter(r=>noSpill(r)&&r.registers<=40);
  assert.equal(eligible.length,9);
  const seen=new Set();
  for(const r of eligible){
    const [w,u,s]=k===510?r.case:[r.case[0],r.case[2],r.case[4]];
    seen.add(w+'-'+u);
    assert([4,8,16].includes(w)&&[32,64,128].includes(u));assert.equal(s,w===4?'0132':'0321');
    assert.equal(r.registers,40);assert.equal(r.loops.length,1);
    const b=r.loops[0];assert.equal(b.mma,4*u);assert.equal(b.count,4*u+7);
    assert.equal(b.pads,3);assert.equal(b.other,4);
    assert.equal((b.end-b.start)/16+1,b.count);
    assert.equal(new Set(b.destinations).size,4);
    const grid=16*k/w,U=k===510?32768:8192;
    assert.equal(BigInt(grid*w*4*2*U)*32768n,70093866270720n);
    // Inverse map: recover the owner, lane and scalar for every output.
    // Require one distinct producer for each tile position.
    const hit=new Set();
    for(let x=0;x<8192;x++){
      const y=x>>6,c=x&63,ty=y>>4,tx=c>>3;
      const a=(ty>>1)*4+(tx>>1),sub=(ty&1)*2+(tx&1),lane=(y&7)*4+((c&7)>>1),h=((y&15)>>3)*2+(c&1);
      const part=Math.floor(a/w),thread=(a%w)*32+lane,j=s.indexOf(String(sub));
      assert(part>=0&&part<16/w&&thread>=0&&thread<w*32&&j>=0);
      hit.add([part,thread,j,h].join('/'));pixels++
    }
    assert.equal(hit.size,8192)
  }
  assert.equal(seen.size,9)
}
const refs=['oracle','ref510'].map(k=>JSON.parse(fs.readFileSync(path.join(__dirname,k+'.json'))));
assert.equal(new Set(refs.flatMap(r=>r.seeds)).size,17);
const checks=refs[0].runs.concat(refs[1].samples);
assert.equal(checks.reduce((n,q)=>n+q.words,0),71024640);
assert.equal(checks.reduce((n,q)=>n+q.errors,0),0);
console.log('R60 occupancy controls, issue identities, compiler records and',pixels,'tile positions checked.');
