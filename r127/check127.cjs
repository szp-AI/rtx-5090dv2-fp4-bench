'use strict';
const path = require('node:path'), fs = require('node:fs'), { createHash } = require('node:crypto');
const assert = require('node:assert/strict');
const root = fs.existsSync(path.resolve(__dirname,'../r112')) ? path.resolve(__dirname,'..') : path.resolve(__dirname,'../release');
const read = name => fs.readFileSync(path.join(__dirname,name));
const sha = b => createHash('sha256').update(b).digest('hex');
const image = JSON.parse(read('image127.json')), plan = image.plan, replay = JSON.parse(read('replay127.json'));
for (const [n,h] of Object.entries(plan.ancestors)) {
  const d = path.join(root,'r'+n), raw = fs.readFileSync(path.join(d,'SHA256SUMS'));
  assert.equal(sha(raw),h);
  for (const row of raw.toString().trimEnd().split('\n')) {
    const [key,file] = row.split('  ');
    assert.equal(file,path.basename(file));
    assert.equal(sha(fs.readFileSync(path.join(d,file))),key);
  }
}
assert.equal(plan.code,sha(read('verify127.cu')));
assert.equal(plan.code,replay.model);
assert.equal(plan.code,image.compiler.unit_sha256);
assert.equal(replay.source,sha(read('test127.cpp')));
const original = fs.readFileSync(path.join(root,'r112','prefix112.json'));
assert.equal(replay.reference,sha(original));
assert.equal(JSON.parse(original).results.length,8);
assert.ok(JSON.parse(original).results.every(x=>x.bound<=8388608 && x.prefix.length===31));
assert.equal(plan.gpu_timing,false);
assert.equal(replay.gpu,false);
assert.ok(image.compiler.options.includes('--gpu-architecture=sm_120a'));
assert.equal(image.reg,40);
assert.equal(image.spill+image.stack,0);
assert.equal(image.static_ops['STG.E.64'],1);
const N=510*128*64, words=31*N, blocks=N/(256*16), total=blocks*31;
assert.deepEqual(plan.geometry,{body:4*N,checks:31,cta:blocks,guard:16384,scratch:2*N,threads:256,tickets:total*8,words:N});
assert.equal(plan.extra_d2h,total*8+32768);
assert.equal(plan.extra_active_bytes,31*(N*6+65536)+8*total);
assert.equal(plan.score_add,0);
assert.equal(replay.body_words,words*8);
assert.equal(replay.tickets,total*8);
assert.equal(replay.coordinate_failures,3*blocks+4*4096);
assert.equal(replay.rejected_shapes,6);
const p=Array.from({length:31},(_,j)=>132*(j+1)+Math.floor(4*(j+1)/31));
assert.deepEqual(plan.prefixes,p);
const integer=new Uint32Array(1), f32=new Float32Array(integer.buffer);
function bits(x){ f32[0]=x; return integer[0]; }
function number(x){ integer[0]=x; return f32[0]; }
let flips=0, cache=0, alt=0, nonzero=0;
// Derive the inverse image of each FP32 prefix using exact integer arithmetic.
for (let u=-2048;u<=2048;u++) {
  for (const s of p) {
    const y=bits(s*u);
    assert.equal(number(y),s*u);
    if (u) nonzero++;
    for(let k=0;k<32;k++) {
      const z=(y^(1<<k))>>>0, val=number(z);
      if (Object.is(val,u*s)) throw Error('invisible bit');
      if (s===132 && Number.isInteger(val/s) && Math.abs(val/s)<=2048 && !Object.is(val,-0)){
        alt++;
        if ((val/s)*264===u*264) throw Error('two equal anchor constraints');
      }
      flips++;
    }
    for(let k=0;k<16;k++) {
      const w=((u^(1<<k))<<16)>>16;
      if (w===u || Math.abs(w)<=2048 && bits(w*s)===y) throw Error('cache alias');
      cache++;
    }
  }
}
assert.deepEqual([flips,cache,alt,nonzero],[replay.bit_flips,replay.changed_units,replay.local_aliases,replay.nonzero_opposite]);
let lo=0,hi=0;
const t=Buffer.alloc(8);
function pack(job,j,b) {
  let id=job;
  for(let i=0;i<3;i++){t[i]=128+id%128; id=Math.floor(id/128);}
  t[3]=128+j;t[4]=128+(b%128);t[5]=128+Math.floor(b/128);t[6]=225;t[7]=223;
}
for(let n=0;n<2**21;n++){
  pack(n,n%31,n%blocks);
  lo^=t.readUInt32LE(0);hi^=t.readUInt32LE(4);
}
assert.equal((hi>>>0)*2**32+(lo>>>0),replay.job_test);
const codes=new Set();
for(let j=0;j<31;j++)for(let b=0;b<blocks;b++){
  pack(0,j,b);
  assert.ok(t.every(x=>x>=128));
  codes.add(t.readUIntLE(3,5));
}
assert.equal(codes.size,total);
console.log('R127 independent CPU check',flips,cache,alt,words,total);
