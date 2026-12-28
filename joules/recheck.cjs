'use strict';
// Recreate interval counts from boundary ranks. Use integer milliwatts for the independent field check.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
const assert=require('node:assert/strict'),crypto=require('node:crypto');
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const root=path.resolve(process.argv[2]||path.join(__dirname,'..'));
const R=fs.existsSync(path.join(root,'g1'))?root:path.join(root,'r38');
const sums=fs.readFileSync(path.join(R,'SHA256SUMS'));
assert.equal(hash(sums),'a99f7cf57cf4ba1693507e53193fd23e020ad4f7db57d8fd34ad814fecc18180');
const pin=Object.fromEntries(sums.toString().trim().split(/\r?\n/).map(s=>s.split(/ +/).reverse()));
const q='q0',o='Or4x1s0O1',ops=70093866270720n;
const almost=(x,y)=>assert(Math.abs(x-y)<1e-8);
const sum=x=>x.reduce((a,b)=>a+b,0);
const runs=[q,o,o,q].map((tag,i)=>{
  const side=i>>1,name='g1/r36/or4/long_'+side+'_'+tag+'.json.gz';
  const b=fs.readFileSync(path.join(R,name));assert.equal(hash(b),pin[name]);
  const d=JSON.parse(z.gunzipSync(b)),m=d.meter;
  assert.equal(tag,d.tag);assert.equal(d.side,side);
  assert.equal(d.n,32768);assert.equal(d.work.ops,Number(ops));
  assert.equal(d.blocks.length,184);assert.equal(d.batch,4);
  assert.equal(d.warm_batches,12);assert.equal(d.launches,688);
  assert.equal(d.status,'complete');assert.equal(d.readback.ok,true);
  assert.equal(d.readback.errors.length,736);assert(d.readback.errors.every(x=>x===0));
  assert.equal(d.readback.words,736*4177920);assert.equal(d.readback.canary_pairs,736);
  const t=d.blocks.slice(12);
  assert.equal(d.wall_ns,t.at(-1)[1]-t[0][0]);assert.equal(d.event_ns,sum(t.map(r=>r[2])));
  assert(d.blocks.every(([a,b,c],j)=>a<b&&c>0&&(!j||a>=d.blocks[j-1][1])));
  assert.equal(m.calls,2);assert.equal(m.hz,1);assert.equal(m.samples.length,22);
  assert(m.samples.every((s,k)=>s.k===k&&s.W>0&&s.limit===400&&!(s.reasons&232)&&
     s.at_ns>=m.a&&s.at_ns<=m.b&&(!k||s.at_ns>m.samples[k-1].at_ns)));
  assert(m.mJ.every(Number.isSafeInteger)&&m.mJ[0]===0&&m.mJ[1]>0);
  return d;
});
assert(runs.every((x,i)=>!i||x.blocks[0][0]>=runs[i-1].end_ns));
for(const i of [0,2]){
  assert.equal(runs[i].binding_sha256,runs[i+1].binding_sha256);
  assert.equal(runs[i].readback.expected,runs[i+1].readback.expected);
}
assert.notEqual(runs[0].binding_sha256,runs[2].binding_sha256);

function rank(v,x,equal){
  let lo=0,hi=v.length;
  while(lo<hi){
    const k=(lo+hi)>>1;
    if(v[k]<x||(equal&&v[k]===x))lo=k+1;else hi=k;
  }
  return lo;
}
function bound(d,delay){
  const m=d.meter,t=d.blocks.slice(12),a=m.a-delay,b=m.b-delay;
  const starts=t.map(r=>r[0]),ends=t.map(r=>r[1]);
  const [l,r]=m.call_ns;
  if(a-l<d.blocks[11][1]||b+r>ends.at(-1))return null;
  const inside=rank(ends,b-r,true)-rank(starts,a+l,false);
  const overlap=rank(starts,b+r,false)-rank(ends,a-l,true);
  assert(inside>0&&inside<=overlap);
  return {min_launches:inside*4,max_launches:overlap*4,mJ:m.mJ[1]};
}
function interior(group,trim){
  const a=group.flatMap(d=>d.meter.samples.slice(trim,-trim).map(s=>Math.round(s.W*1000)));
  return {n:a.length,avg_W:sum(a)/(1000*a.length),min_W:Math.min(...a)/1000,max_W:Math.max(...a)/1000};
}
function stats(records){
  const arm=tag=>records.filter(d=>d.tag===tag);
  const results={};
  for(const tag of [q,o]){
    const a=arm(tag),b=a.map(d=>bound(d,0));
    const mj=sum(b.map(x=>x.mJ)),n=sum(a.map(d=>d.launches));
    const w=sum(a.map(d=>d.wall_ns));
    results[tag]={wall_TOPS:Number(ops*BigInt(n))/(1000*w),energy_mJ:mj,
      nominal_meter_W:mj*1e6/sum(a.map(d=>d.meter.b-d.meter.a)),
      J_per_equivalent_launch:['max_launches','min_launches'].map(k=>mj/(1000*sum(b.map(x=>x[k])))),
      interior:interior(a,1)};
  }
  const A=results[q],B=results[o];
  return {arms:results,
    savings_percent:A.J_per_equivalent_launch.map((x,i)=>100*(1-B.J_per_equivalent_launch[1-i]/x)),
    speed_percent:100*(B.wall_TOPS/A.wall_TOPS-1),
    interior_difference_W:A.interior.avg_W-B.interior.avg_W,
    minimum_separation_W:A.interior.min_W-B.interior.max_W};
}
const all=stats(runs),sides=[stats(runs.slice(0,2)),stats(runs.slice(2))];
const delays=[0,25,50,100,200,500,1000],scan=delays.map(ms=>runs.map(d=>bound(d,ms*1e6)));
const trim=[1,2,3,4,5].map(k=>{
  const a=interior([runs[0],runs[3]],k),b=interior([runs[1],runs[2]],k);
  return {trim:k,n_per_arm:a.n,difference_W:a.avg_W-b.avg_W,minimum_separation_W:a.min_W-b.max_W};
});
const maxFixedLag=Math.min(...runs.map(d=>d.meter.a-d.meter.call_ns[0]-d.blocks[11][1]));
assert(runs.every(d=>bound(d,maxFixedLag))&&runs.some(d=>!bound(d,maxFixedLag+1)));
if(process.argv[3]){
  const other=JSON.parse(fs.readFileSync(process.argv[3]));
  assert.equal(maxFixedLag,other.maximum_common_lag_ns);
  for(const [i,item] of trim.entries())for(const k of Object.keys(item))
    almost(item[k],other.interior[i][k]);
  sides.forEach((s,i)=>{
    almost(s.interior_difference_W,other.interior_by_side[i].difference_W);
    almost(s.minimum_separation_W,other.interior_by_side[i].minimum_separation_W);
  });
  assert.equal(other.qualified,null);assert.equal(other.lag_scan.length,delays.length);
  other.lag_scan.forEach((line,i)=>{
    assert.equal(line.lag_ms,delays[i]);
    assert.deepEqual(line.windows.map(d=>d.work),scan[i]);
    if(i>0)assert.equal(line.pooled,null);
    else for(const [j,x] of [...sides,all].entries()){
      const ref=j===2?line.pooled:line.sides[j];
      x.savings_percent.forEach((v,k)=>almost(v,ref.Or4_savings_percent[k]));
      for(const tag of [q,o])x.arms[tag].J_per_equivalent_launch.forEach((v,k)=>
          almost(v,ref.J_per_equivalent_launch[tag][k]));
    }
  });
  for(const tag of [q,o])for(const key of ['wall_TOPS','energy_mJ','nominal_meter_W'])
    almost(all.arms[tag][key],other.pooled[tag][key]);
}
console.log(JSON.stringify({pooled:all,sides,trim,maximum_common_lag_ns:maxFixedLag,
  paired_python:!!process.argv[3],device_pass:null},null,2));
