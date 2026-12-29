// Reduce the held-out and control times independently using integer arithmetic.
'use strict';
const assert=require('node:assert/strict'),zlib=require('node:zlib'),fs=require('node:fs');
const path=require('node:path'),crypto=require('node:crypto');
const root=fs.existsSync(path.resolve(__dirname,'../r61'))?path.resolve(__dirname,'..'):path.resolve(__dirname,'../release');
const {replay}=require(path.join(root,'r61','independent.cjs'));
const pair=require(path.join(root,'r61','balanced.cjs'));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const read=f=>fs.readFileSync(path.resolve(__dirname,f));
const chain=JSON.parse(read('chains.json'));
assert.equal(sha(read('chains.json')),'4d3f13eebc451ab23ebdddcc90d03ccdfbd5a78887d465ab2cf07ef2329f3b06');
assert.equal(Object.keys(chain).length,10);
for(const [t,v] of Object.entries(chain)){
  const q=t==='q0',n=q?16:4,u=q?16:Number(t.split('x')[1]);
  assert.equal(v.matrix,n*u);assert.equal(v.pairs,n);assert.equal(v.carry,n);
  assert.equal(v.grid_chains,510*64);assert.equal(v.stores_exact,true);assert.equal(v.output_scalars,4*n);
  assert.equal(v.changed,q?8:0);
  assert.deepEqual(v.reuse,q?[0,16,0,0,254]:[0,u*2-1,0,0,4*u-2]);
  let cycles=0,sites=0;
  for(const [k,r] of Object.entries(v.instruction_distance)){sites+=r;cycles+=r*Number(k)}
  assert.equal(sites,v.matrix);assert.equal(cycles,n*(n*u+(q?8:7)));
}
const compare=(x,y)=>assert(Number.isFinite(x)&&Math.abs(x-y)<Math.max(1,Math.abs(y))*1e-12);
function verify(d,doc){
  const out=replay(d),chosen=out.selected;
  for(const [tag,n] of Object.entries(d.device_capacity)){
    const nt=tag==='q0'?128:32*Number(tag.slice(1).split('x')[0]);
    assert(n*nt*(tag==='q0'?134:40)<=65536);
  }
  assert.deepEqual(doc.positions,out.positions);assert.deepEqual(doc.coverage.active,out.active);
  for(const [k,v] of Object.entries(out.monitor))assert.equal(doc.coverage[k],v);
  assert.equal(doc.continuous_test,false);assert.equal(doc.power_certified,false);
  assert.deepEqual(doc.result,d.summary);
  const ops=510n*128n*64n*128n*2n*65536n;
  const mk=(n,t)=>Number(ops*BigInt(n))/Number(BigInt(t)*1000n);
  for(const clock of ['wall_ns','event_ns']){
    const z=doc.metrics[clock];
    for(const phase of ['screen','holdout']){
      const src=d.rows.filter(x=>x.phase===phase),keys=Array.from(new Set(src.map(t=>t.tag))).sort();
      assert.deepEqual(Object.keys(z[phase]).sort(),keys);
      for(const k of keys){
        const group=src.filter(t=>t.tag===k),x=z[phase][k];
        const time=group.reduce((n,v)=>n+v[clock],0);
        const total=group.reduce((n,v)=>n+v.checked_ns-v.include_start,0);
        assert.equal(x.ns,time);assert.equal(x.verified_ns,total);assert.equal(x.n,phase==='holdout'?48:16);
        compare(x.TOPS,mk(x.n,time));compare(x.with_readback_TOPS,mk(x.n,total));
        compare(x.best_batch,mk(4,Math.min(...group.map(t=>t[clock]))));
        if(phase==='screen'){
          const spots=src.flatMap((t,i)=>t.tag===k?[i%11+1]:[]);
          assert.deepEqual(doc.screen_positions[k],spots)
        }
      }
    }
    assert.equal(z.by_input.length,6);
    for(const j of [3,4,5,6,7,8]){
      const rows=d.rows.filter(t=>t.phase==='holdout'&&t.index===j);
      const sum=t=>rows.reduce((s,x)=>s+(x.tag===t?x[clock]:0),0);
      const q=sum('q0'),dup=sum('q0_repeat'),w=sum(chosen),f=z.by_input[j-3];
      assert.deepEqual(f.ns,[q,dup,w]);assert.equal(f.index,j);
      compare(f.ratio,q/w);compare(f.control2_ratio,dup/w);
      assert.equal(f.faster_than_both,w<Math.min(q,dup));
      assert.equal(f.above_both_line,25561n*BigInt(w)<25000n*BigInt(Math.min(q,dup)));
    }
    assert.equal(z.faster_both_count,z.by_input.filter(t=>t.faster_than_both).length);
    assert.equal(z.above_both_line_count,z.by_input.filter(t=>t.above_both_line).length);
    const seats=Object.values(out.positions).map(q=>q[clock].picked_ratio);
    const inputs=z.by_input.map(q=>q.ratio);
    assert.deepEqual(z.input_bounds,[Math.min(...inputs),Math.max(...inputs)]);
    assert.deepEqual(z.position_bounds,[Math.min(...seats),Math.max(...seats)]);
  }
  const m=d.samples,first=d.rows[20],last=d.rows.at(-1);
  const a=m.findLastIndex(x=>x.sample_ns<=first.include_start),b=m.findIndex(x=>x.start_ns>=last.checked_ns);
  assert.deepEqual(doc.coverage.bracket,[a,b]);
  const W=2000000*(m[b].delta_mJ-m[a].delta_mJ)/(m[b].e0_ns+m[b].e1_ns-m[a].e0_ns-m[a].e1_ns);
  compare(doc.coverage.bracket_W,W);
  assert.equal(doc.coverage.power_certified,false);assert.equal(doc.coverage.checkpoints,215);
  return {picked:chosen,heldout:out.both,passed:false}
}
if(require.main===module){
  const b=read('measured.json.gz'),doc=JSON.parse(read('analysis.json'));
  assert.equal(doc.evidence_sha256,sha(b));
  console.log(JSON.stringify(verify(JSON.parse(zlib.gunzipSync(b)),doc)));
  const raw=read('paired.json.gz');
  assert.equal(sha(raw),doc.paired_sha256);
  const stamp=linked(JSON.parse(zlib.gunzipSync(b)),sha(b),JSON.parse(zlib.gunzipSync(raw)),doc);
  console.log(JSON.stringify(stamp));
}
function linked(d,hash,z,doc){
  const v=pair.verify(d,hash,z),c=doc.confirmation;
  assert.equal(c.pick,v.selected);assert.deepEqual(c.summary,z.summary);
  assert.deepEqual(c.coverage.active,v.active);assert.deepEqual(c.history,v.history);
  for(const [k,value] of Object.entries(v.monitor))assert.equal(c.coverage[k],value);
  assert.equal(c.primary_signal,d.summary.heldout_signal);
  return {selected:v.selected,paired:v.signal,paired_both:v.all_directions,qualified:false};
}
module.exports={verify,linked};

function day(v){
  const json=JSON.stringify(v.hours.map(r=>Object.fromEntries(Object.keys(r).sort().map(k=>[k,r[k]]))));
  assert.equal(sha(json),v.sha256);assert.equal(v.difficulty,2097152);
  assert.equal(v.unit,String(1n<<53n));assert.equal(v.hours.length,24);
  assert.equal(v.meter_calibrated,false);assert.equal(v.pool_reconciled,false);
  assert.equal(v.reported_work_available,false);
  let hashes=0n,seconds=0,shown=0,power=0,accepted=0,supported=0;
  for(let i=0;i<v.hours.length;i++){
    const h=v.hours[i];assert.equal(h.hour,i);assert.equal(h.covered_s+h.logged_gap_s+h.unpaired_s,3600);
    assert(Object.values(h).every(k=>Number.isSafeInteger(k)&&k>=0));
    assert(h.power_samples>=h.cap_changes);
    assert.equal(Object.keys(h).length,14);
    assert(h.supported<=h.accepted);supported+=h.supported;
    for(const k of ['errors','stale','invalid','reported_W_s','reported_tenths_s'])assert(Object.hasOwn(h,k));
    assert(h.clock_excluded===0||(h.clock_excluded===1&&h.power_samples===0));
    hashes+=BigInt(h.accepted)*BigInt(v.difficulty)*4294967296n;
    seconds+=h.covered_s;shown+=h.reported_tenths_s;power+=h.reported_W_s;accepted+=h.accepted
  }
  const by_count=hashes>=400000000000000n*86400n;
  assert.equal(by_count,accepted>=3837);
  return {accepted,supported,supported_TH_s:Number(BigInt(supported)<<53n)/86400e12,
          work_hashes:String(hashes),accepted_TH_s:Number(hashes)/86400e12,
          reported_TH_s:shown/(seconds*10),display_W:power/seconds,by_count,pool_verified:false}
}
module.exports.day=day;
if(require.main===module)console.log(JSON.stringify(day(JSON.parse(read('day.json')))));

// Independently cover every 24 h window with 25 consecutive bins.
// The optimistic variant is a sensitivity bound only.
function periods(v){
  assert.equal(v.pool_reconciled,false);assert.equal(v.meter_calibrated,false);
  assert.equal(v.unit,'9007199254740992');assert.equal(v.hours.length,75);
  assert.deepEqual(v.hour_columns,'seconds accepted stale invalid errors covered_s logged_gap_s unpaired_s reported_tenths_s'.split(' '));
  const prefix=[[0,0,0,0,0]],days=[];
  for(const [i,x] of v.hours.entries()){
    assert.equal(x.length,9);assert(x.every(n=>Number.isSafeInteger(n)&&n>=0));
    assert.equal(x[0],i===74?129:3600);
    assert.equal(x[0],x[5]+x[6]+x[7]);
    const u=[x[0],x[1],x[2]+x[3],x[6]+x[7],x[4]];
    const prev=prefix.at(-1),next=prev.map((n,j)=>n+u[j]);
    assert(next.every(Number.isSafeInteger));prefix.push(next);
    if((i+1)%24===0)days.push(next.map((n,k)=>n-prefix[i-23][k]));
  }
  assert.equal(prefix.at(-1)[0],266529);let best=0,opt=null;
  for(let right=25;right<prefix.length;right++){
    const [total,ok,other,gap]=prefix[right].map((v,k)=>v-prefix[right-25][k]);
    assert(total>=86400);
    const d=86400-gap,all=ok+other;
    best=Math.max(best,ok);
    assert(d>0);
    if(!opt||BigInt(opt.n)*BigInt(d)<BigInt(all)*BigInt(opt.d))opt={n:all,d};
  }
  const unit=BigInt(v.unit),goal=400000000000000n;
  const p=v.power;
  assert.equal(p.initial[0],1);assert.equal(p.half_hours.length,47);
  assert.deepEqual(Object.keys(p).sort(),['energy_mJ_span_ns_x2','half_hours','initial','last_index','observations','partial_span','planned_index']);
  const end=p.last_index, rem=end%1800, cut=Math.floor(end/1800);
  assert.equal(p.planned_index,84600);assert(Number.isSafeInteger(end)&&end>0&&end<=84600);
  assert.equal(p.initial.length,5);
  assert(p.initial.every(n=>n===0||n===1));
  let mJ=0n,ns=0n,valid=0,above=0;
  function split(z){
    assert(Array.isArray(z)&&z.length===2&&z.every(n=>Number.isSafeInteger(n)&&n>=0)&&z[1]>0);
    return z.map(BigInt);
  }
  let totals=[...p.initial];
  for(const [i,[counts,pair]] of p.half_hours.entries()){
    assert.equal(counts.length,5);
    const capacity=i<cut?1800:i===cut?rem:0;
    if (i>=cut)assert.equal(pair,null);
    if (i===Math.ceil(end/1800)-1)assert(counts[0]>0);
    assert(counts[0]<=capacity);
    assert(counts.every(n=>Number.isSafeInteger(n)&&n>=0&&n<=counts[0]&&counts[0]<=1800));
    totals=counts.map((n,j)=>n+totals[j]);
    if(pair===null)continue;
    assert(pair.every(n=>Number.isSafeInteger(n)&&n>=0));
    assert(pair[1]>0&&counts[0]>0);
    const [e,d]=split(pair);mJ+=e;ns+=d;valid++;
    if(e*2000000n>400n*d)above++;
  }
  assert.deepEqual(totals,p.observations);
  if (p.partial_span!==null){
    assert(rem>0);
    const [a,b]=split(p.partial_span);mJ+=a;ns+=b;
  }
  const sumOK=valid===cut && (!rem || p.partial_span!==null);
  const full=split(p.energy_mJ_span_ns_x2);
  assert(mJ<=full[0] && ns<=full[1]);
  if(totals[0]===end+1)assert(sumOK);
  if(sumOK)assert.deepEqual([mJ,ns],full);
  return {days,upper_accepted:best,favorable:opt,observations:totals,valid,above,
          partial_seconds:rem,missing_inside:end+1-totals[0],after_end:84600-end,
          energy_W:Number(full[0]*2000000n)/Number(full[1]),closed:end===84600,
          below_target:BigInt(best)*unit<goal*86400n,even_favorable_below:BigInt(opt.n)*unit<goal*BigInt(opt.d)}
}
module.exports.periods=periods;
if(require.main===module)console.log(JSON.stringify(periods(JSON.parse(read('periods.json')))));
