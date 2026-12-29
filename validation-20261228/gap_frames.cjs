'use strict';
// Independent assembly of the original R74 group and whole-record commitments.
// Timing and interval bounds are cross-checked separately in gap_windows.cjs.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),
  H=require('node:crypto'),zlib=require('node:zlib'),{policy}=require('./gap_windows.cjs');
const file=(dir,name)=>fs.readFileSync(path.join(dir,name));
const json=(dir,name)=>JSON.parse(file(dir,name));
const sha=b=>H.createHash('sha256').update(b).digest('hex');
const shape=(x,n)=>Array.isArray(x)&&x.length===n&&x.every(t=>Number.isSafeInteger(t)&&t>=0);
function frames(refs,n,pilot) {
  const all=H.createHash('sha256'),pages=[];
  assert(n>0&&n%16===0&&(pilot?n===2048:n<=99744));
  const seen=new Set();
  for(let i=0;i<n;i+=16){
    const side=Number(i>=(pilot?1024:77824));
    const first=(pilot?([2048,58000-1024][side]):([4096,60000-77824][side]))+i;
    const a=refs[side],j=first*68,frame=Buffer.alloc(1664);
    assert(first>=0&&first+16<=86080);
    for(let k=0;k<16;k++){
      const o=j+64*k,wire=a.toString('hex',o,o+32);
      assert(!seen.has(wire));seen.add(wire);
      a.copy(frame,96*k,o,o+64);
      a.copy(frame,96*k+64,o+32,o+64);
    }
    for(let block=0;block<4;block++){
      const off=j+1024+32*(block>>1);
      a.copy(frame,1536+block*32,off,off+32);
    }
    pages.push(sha(frame));
    all.update(frame);
  }
  return [pages,all.digest('hex')];
}
function verify(data,report,refs,prior=null) {
  assert.equal(sha(data),report.source);
  const capture=zlib.gunzipSync(data),m=JSON.parse(capture),s=m.segment;
  const pilot=prior===null;
  assert.equal(m.mode,pilot?'pilot':'duration');assert.equal(m.mode,report.mode);
  assert.equal(m.series,policy.deferred_series);assert.equal(m.tag,'late');
  assert.equal(m.kind,'device');assert.equal(m.pilot,prior);assert.equal(m.pilot,report.pilot);
  for(const flag of [s.guards,m.complete,m.seen,m.after_release,m.final_check,report.ready,
    report.monitor.energy.consistent,report.monitor.energy.enough_coverage])assert.equal(flag,true);
  assert.equal(s.errors,0);
  const n=s.rows.length,wall=s.end_ns-s.start_ns;
  assert.equal(s.units,n);assert.equal(report.shots,n);assert.equal(report.ns,wall);
  assert.equal(n*4177920,s.words);assert.equal(report.words,s.words);
  const [pages,roll]=frames(refs,n,pilot);
  assert.deepEqual(s.page_hashes,pages);assert.equal(s.record_hash,roll);assert.equal(roll,report.record);
  const k=s.decisions;
  assert.equal(k.length,n/16+1);
  if(!pilot)assert(k.at(-2)<s.start_ns+1800e9&&k.at(-1)>=s.start_ns+1800e9&&wall<1803e9);
  else assert(wall>0&&wall<90e9);
  let total=0n;
  for(let i=n-1;i>=0;i--) {
    const r=s.rows[i],next=s.rows[i+1];
    assert(shape(r,14));
    const [a,b,c,ref,z,h,y,j,u,p,v,t,w,span]=r;
    assert(s.boot_ns<=a&&a<b&&b<=c&&c<=ref&&ref<=h&&h<=y&&y<=j&&j<=s.drain_ns);
    if(next)assert(ref<=next[0]&&next[2]<=z&&z<=next[3]&&z<=next[4]&&y<=next[5]&&j<=next[7]);
    else assert(ref<=k.at(-1)&&k.at(-1)<=z&&z<=s.rows[n-3][5]);
    if(i%16===0)assert((i?s.rows[i-1][3]:s.boot_ns)<=k[i>>4]&&k[i>>4]<=a);
    if(i+6<n)assert(j<=s.rows[i+6][0]);
    if(i+3<n)assert(y<=s.rows[i+3][0]);
    if(i+2<n)assert(h>=s.rows[i+2][3]);
    assert(c<=z&&z<=h&&u>0&&v>0&&w>0&&span>0);
    assert(Math.abs(u+p+v+t+w-span)<=6000);
    total+=BigInt(v);
  }
  assert.equal(total,BigInt(report.event_ns));
  const ops=BigInt(n)*BigInt(policy.kernel_ops),req=3352000n*BigInt(wall);
  assert.equal(report.required,Number((req+BigInt(policy.kernel_ops)-1n)/BigInt(policy.kernel_ops)));
  assert.equal(report.duration_pass,pilot?null:ops>=req);
  const samples=m.samples,marks=m.checkpoints;
  assert.equal(report.monitor.observations,samples.length);assert.equal(marks.length,n+16);
  assert(samples.every(a=>a.limit===400&&a.enforced===400&&a.C<63&&a.W>0&&(a.flags&232)===0));
  let lo=0,hi=0,lower=0,upper=0,gap=0;
  for(let i=0;i<samples.length;i++) {
    const a=samples[i];
    if(i)assert(samples[i-1].sample_ns<a.start_ns&&samples[i-1].delta_mJ<=a.delta_mJ);
    if(i>12&&i<samples.length-2)gap=Math.max(gap,a.e1_ns-samples[i-1].e0_ns);
    if(a.e1_ns<=s.start_ns)lo=i;
    if(a.e0_ns>=s.start_ns&&!hi)hi=i;
    if(a.e1_ns<=s.end_ns)lower=i;
    if(a.e0_ns>=s.end_ns&&!upper)upper=i;
  }
  assert(gap<=1e9&&gap===report.monitor.max_gap_ns&&0<lo&&lo<hi&&hi<lower&&lower<upper);
  const energy=[samples[lower].delta_mJ-samples[hi].delta_mJ,samples[upper].delta_mJ-samples[lo].delta_mJ];
  assert(energy[0]>0&&energy[0]<=energy[1]);
  return {source:sha(capture),archive:sha(data),energy_mJ:energy,record:roll,n,elapsed_ns:wall};
}
function load(dir,reserve,base) {
  const ref=[reserve,base].map(d=>file(d,'expected.bin'));
  assert.deepEqual(ref.map(sha),json(__dirname,'gpu_run.json').manifests.reverse());
  const pilot=verify(file(dir,'pilot.json.gz'),json(dir,'pilot.json'),ref);
  return {pilot,ref};
}
function run(dir,reserve,base,flag){
  const {pilot,ref}=load(dir,reserve,base);
  if(flag==='--pilot-only')return console.log('Pilot frames and commitments',pilot.n,pilot.energy_mJ);
  const d=verify(file(dir,'duration.json.gz'),json(dir,'duration.json'),ref,pilot.archive);
  const expected=json(__dirname,'gap_comparison.json').deferred;
  assert.equal(expected.source,d.source);assert.equal(expected.archive,d.archive);
  assert.equal(expected.pilot,pilot.archive);assert.equal(expected.receipt,d.record);
  assert.equal(expected.shots,d.n);assert.equal(expected.elapsed_ns,d.elapsed_ns);
  assert.deepEqual(d.energy_mJ,expected.monitor.energy_mJ);
  console.log('Both R74 frame sequences and energy endpoints verified',pilot.n,d.n);
}
if(require.main===module)run(...process.argv.slice(2));
module.exports={frames,verify,load};
