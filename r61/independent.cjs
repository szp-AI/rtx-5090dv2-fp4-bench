// Rebuild the schedule and independently apply strict integer comparisons.
'use strict';
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
const zlib=require('node:zlib'),crypto=require('node:crypto');
const read=k=>fs.readFileSync(path.join(__dirname,k));
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const head=read('host.json'),plan=JSON.parse(head),{seeds,samples}=plan.inputs;
assert.equal(sha(head),'acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96');
assert.equal(plan.device_run,false);assert.equal(plan.inputs.device_run,false);
assert.equal(seeds.length,9);assert.equal(new Set(seeds).size,9);
assert(seeds.every(s=>typeof s==='string'&&BigInt(s)>=2n**63n&&BigInt(s)<2n**64n));
assert.equal(new Set(samples.map(x=>x.output_sha256)).size,9);
const words=510*128*64,ops=BigInt(words)*2n*128n*2n*32768n;
assert.equal(words,4177920);assert.equal(ops,70093866270720n);
samples.forEach((r,i)=>{
  assert.equal(r.words,words);assert.equal(r.errors,0);
  assert.equal(r.rounds,i===0?1:32768);
});
const arms=Object.keys(plan.arms).sort(),keys=['q0'],repeat='q0_repeat';
for(const w of [4,8,16])for(const u of [32,64,128]){
  const tag='c'+w+'x'+u;keys.push(tag);
  const x=plan.arms[tag];
  assert.deepEqual(x.case,[w,u,w===4?'0132':'0321']);
  assert.equal(x.grid*x.nt,32*16*510);assert.equal(x.nt,32*w);
  assert.equal(x.reg,40);assert.equal(x.blocks*x.nt,1536);
  assert.equal(x.grid,x.blocks*170);
}
assert.equal(plan.arms.q0.source,sha(read('q0.cu')));
assert.deepEqual(arms,keys.sort());
assert.equal(new Set(arms.map(t=>plan.arms[t].image)).size,10);
const sorted=(a,k)=>a.slice().sort((s,t)=>sha(k(s)).localeCompare(sha(k(t)),'en'));
const exp=[];
arms.forEach(t=>exp.push(['layout',0,0,t,1]));
arms.slice().reverse().forEach(t=>exp.push(['warm',1,0,t,1]));
function pair(phase,n,ts){
  for(let side=0;side<=1;side++)
    for(const t of (side?[...ts].reverse():ts))exp.push([phase,n,side,t,4]);
}
for(const i of [1,2])pair('screen',i,sorted([...arms,repeat],t=>seeds[i]+'|'+t));
const hp=sorted([3,4,5,6,7,8],i=>seeds[i]);
const trio=['pick','q0',repeat];
let j=0;
for(const a of trio)for(const b of trio)for(const c of trio)
  if(new Set([a,b,c]).size===3)pair('holdout',hp[j++],[a,b,c]);
assert.deepEqual(plan.schedule,exp);
const launches=exp.reduce((v,x)=>v+x[4],0);
assert.equal(launches,340);assert.equal(words*launches,1420492800);
function near(actual,v){
  assert(Number.isFinite(actual)&&Math.abs(actual-v)<=Math.max(1,Math.abs(v))*1e-13);
}
function replay(d){
  assert(d.complete===true&&d.seen===true&&d.final_check===true&&d.after_release===true);
  assert.equal(d.input_contract,sha(head));
  for(const file of ['protocol.py','preflight.py','observer.py','device.py'])
    assert.equal(d.code[file],sha(read(file)));
  assert.equal(d.rows.length,exp.length);
  const a={};
  for(const [i,x] of d.rows.entries()){
    const [mode,index,side,t,count]=exp[i];
    if(mode==='screen'&&t!=='q0'&&t!==repeat){
      const v=(a[t]??=[0,0]);v[side]+=x.wall_ns
    }
    assert.deepEqual([x.phase,x.index,x.side,x.tag,x.count],[mode,index,side,t==='pick'?d.winner:t,count]);
    assert.equal(x.words,count*words);assert.equal(x.errors,0);assert.equal(x.boundaries,true);
    assert.equal(x.end_ns-x.begin_ns,x.wall_ns);
    assert(x.include_start<=(x.begin_ns)&&x.end_ns<x.checked_ns);
    assert(i===0||d.rows[i-1].checked_ns<=x.include_start);
    assert([x.wall_ns,x.event_ns].every(n=>Number.isSafeInteger(n)&&n>0));
    assert(x.wall_ns<1400000000&&x.event_ns<1200000000);
  }
  const worst=t=>Math.max(...a[t]),combined=t=>a[t][0]+a[t][1];
  const picked=Object.keys(a).sort((i,j)=>worst(i)-worst(j)||combined(i)-combined(j)||(i<j?-1:i>j?1:0))[0];
  assert.equal(d.winner,picked);
  const q=d.summary,held=[],initial=[],ratios=[];
  assert.equal(q.selected,picked);assert.equal(q.qualification,false);
  assert.equal(q.launches,340);assert.equal(q.words,1420492800);
  for(const phase of ['screen','holdout'])for(const timer of ['wall_ns','event_ns']){
    const tests=q.scores[phase][timer];assert.equal(tests.length,3);
    for(const [i,side] of [0,1,null].entries()){
      const z=tests[i];assert.equal(z.side,side);
      const T={},C={};
      for(const row of d.rows)if(row.phase===phase&&(side===null||row.side===side)){
        const k=row.tag;
        T[k]=(T[k]||0n)+BigInt(row[timer]);C[k]=(C[k]||0n)+BigInt(row.count);
      }
      const fields=Object.keys(T).sort();
      assert.deepEqual(fields,phase==='screen'?[...arms,repeat].sort():[picked,'q0',repeat].sort());
      assert.deepEqual(Object.keys(z.rate).sort(),fields);
      const n=BigInt((phase==='screen'?8:24)*(side===null?2:1));
      const absolute=t=>n*ops*100n>231178n*1000n*T[t];
      const faster=(t,ref)=>25000n*T[ref]>25561n*T[t];
      const signals=[];
      for(const t of fields){
        assert.equal(C[t],n);
        near(z.rate[t],Number(ops*n)/Number(1000n*T[t]));
        if(t!==repeat&&t!=='q0'&&(absolute(t)||faster(t,'q0')))signals.push(t);
      }
      assert.deepEqual(z.signals,signals);
      assert.equal(z.over_baseline,faster(picked,'q0'));
      assert.equal(z.over_both,faster(picked,'q0')&&faster(picked,repeat));
      assert.equal(z.over_absolute,absolute(picked));
      assert.equal(z.over_fine,n*ops*10000n>23117824n*1000n*T[picked]);
      assert.equal(z.reaches_target,n*ops>=3352n*1000n*T[picked]);
      near(z.picked_ratio,Number(T.q0)/Number(T[picked]));
      near(z.repeat_ratio,Number(T.q0)/Number(T[repeat]));
      if(phase==='screen')initial.push(signals.length>0);
      else if(side!==null){held.push(z);ratios.push(Math.abs(z.repeat_ratio-1))}
    }
  }
  assert.equal(q.heldout_signal,held.some(x=>x.signals.length>0));
  assert.equal(q.both_directions,held.every(x=>x.signals.length>0));
  assert.equal(q.target_all,held.every(x=>x.reaches_target));
  assert.equal(q.screen_signal,initial.some(Boolean));
  near(q.A_A_max_ratio_deviation,Math.max(...ratios));
  const {active,monitor}=auditMeter(d,['screen','holdout']);
  const positions={};
  for(const side of [0,1])for(let position=1;position<=3;position++){
    const compare={};
    const h=d.rows.filter(x=>x.phase==='holdout'&&x.side===side).filter((x,i)=>i%3===position-1);
    assert.equal(new Set(h.map(x=>x.index)).size,6);
    for(const timer of ['wall_ns','event_ns']){
      const at=t=>{
        const list=h.filter(r=>r.tag===t);
        assert.equal(list.length,2);return list[0][timer]+list[1][timer]
      };
      const base=at('q0'),copy=at(repeat),test=at(picked);
      compare[timer]={picked_ratio:base/test,repeat_ratio:base/copy,above_both:test<Math.min(base,copy),
        relative_line:BigInt(test)*25561n<BigInt(base)*25000n};
    }
    positions[side+'-'+position]=compare;
  }
  return {selected:picked,both:q.both_directions,target_all:q.target_all,qualification:false,positions,active,monitor}
}
if(require.main===module){
  if(process.argv.length===2)console.log('Plan only. 10 images, 100 batches, 340 launches, 1420492800 output words.');
  else{
    assert.equal(process.argv.length,3);
    const outcome=replay(JSON.parse(zlib.gunzipSync(fs.readFileSync(process.argv[2]))));
    console.log(JSON.stringify(outcome))
  }
}
module.exports={replay,auditMeter};

// Validate the actual shape before arithmetic, comparisons, bit masks or aggregation.
// The NVML reader reports integer flags and clock fields and real-valued loads.
function sampleFields(x,recheck,id){
  const numeric=['limit','enforced','W','external','compute'];
  const ints=['C','util','clock','flags','new_mixed',...(recheck?
    ['census0_ns','census1_ns','power0_ns','power1_ns']:
    ['start_ns','e0_ns','e1_ns','sample_ns','delta_mJ','retry_bad'])];
  assert(x!==null&&typeof x==='object'&&!Array.isArray(x));
  assert.deepEqual(Object.keys(x).sort(),[...numeric,...ints].sort());
  assert(Object.values(x).every(v=>Number.isFinite(v)&&v>=0));
  assert(ints.every(k=>Number.isSafeInteger(x[k])));
  assert(x.clock<100000&&x.W<2000&&x.util<=100&&x.C<63);
  assert(x.limit===400&&x.enforced===400&&(BigInt(x.flags)&232n)===0n);
  assert(x.compute<=x.external&&x.external<35&&x.compute<.5);
  if(id<12)assert(x.C<60&&x.util<25&&x.W<170);
}
function auditMeter(d,required){
  assert(d.final_check===true&&d.after_release===true&&d.seen===true);
  assert([d.samples,d.rows,d.checkpoints,d.rechecks].every(Array.isArray));
  assert(Number.isSafeInteger(d.end_ns)&&d.end_ns>0&&d.end_ns<120000000000);
  const m=d.samples;
  for(const [i,x] of m.entries())sampleFields(x,false,i);
  assert(m[0].start_ns>0&&m[0].delta_mJ===0);
  for(const r of d.rows){
    for(const k of ['include_start','begin_ns','end_ns','checked_ns','wall_ns','event_ns'])
      assert(Number.isSafeInteger(r[k])&&r[k]>=0);
    assert(r.wall_ns>0&&r.event_ns>0);
  }
  assert(m.length>=15&&m[12].sample_ns<d.rows[0].include_start);
  assert(m.at(-2).start_ns>d.rows.at(-1).checked_ns&&d.end_ns>m.at(-1).sample_ns);
  for(const [i,s] of m.entries()){
    if(i>=4)assert(m.slice(i-4,i+1).some(y=>y.external<15));
    assert(s.start_ns<=s.e0_ns&&s.e0_ns<=s.e1_ns&&s.e1_ns<=s.sample_ns);
    if(i)assert(m[i-1].sample_ns<s.start_ns&&s.delta_mJ>=m[i-1].delta_mJ);
  }
  // Replay every guard, including the no-read decisions. The trial has 12
  // idle checks, one post-upload, 2 per batch and 2 final forced checks.
  assert.equal(d.checkpoints.length,15+2*d.rows.length);
  const active=Object.fromEntries(d.rows.map(r=>[r.phase,0]));
  let cur=0,prev=0;
  for(const [i,point] of d.checkpoints.entries()){
    assert(Array.isArray(point)&&point.length===2&&point.every(Number.isSafeInteger));
    const [start,id]=point;
    assert(Number.isSafeInteger(start)&&start>=prev);
    const live=i>=13&&i<d.checkpoints.length-2;
    const take=!live||(start-m[cur-1].start_ns>=205000000);
    assert.equal(id,take?cur:-1);
    if(take)assert.equal(start,m[cur].start_ns);
    prev=take?m[cur++].sample_ns:start;
    if(live){
      const batch=d.rows[Math.floor((i-13)/2)];
      if(i%2===1)assert(batch.include_start<=start&&prev<=batch.begin_ns);
      else assert(batch.end_ns<=start&&prev<=batch.checked_ns);
      if(take)active[batch.phase]++;
    }
  }
  assert.equal(cur,m.length);assert(required.every(k=>active[k]>0));
  assert(m[11].start_ns>=11900000000);
  for(let k=1;k<12;k++)assert(m[k].start_ns-m[k-1].sample_ns>=990000000);

  const all=[...m];
  const bad=m.flatMap((s,i)=>s.retry_bad?[i]:[]);
  assert.deepEqual(d.rechecks.map(q=>q[0]),bad);
  for(const item of d.rechecks){
    assert(Array.isArray(item)&&item.length===5);
    const [id,delay,missing,p,q]=item,r=m[id];
    assert([id,delay,missing].every(Number.isSafeInteger));
    assert(id>0&&id<m.length&&missing===r.retry_bad&&delay>=88000000&&delay<350000000);
    for(const a of [p,q]){
      sampleFields(a,true,id);
      assert(a.census0_ns<=a.census1_ns&&a.census1_ns<=a.power0_ns&&a.power0_ns<=a.power1_ns);
    }
    assert(p.census0_ns===r.start_ns&&q.census0_ns>=p.power1_ns+delay);
    assert(q.census1_ns<=r.e0_ns&&r.e1_ns<=q.power0_ns&&q.power1_ns<=r.sample_ns);
    for(const k of ['W','C','util','clock','flags','limit','enforced'])assert.equal(q[k],r[k]);
    for(const k of ['compute','external','new_mixed'])assert.equal(r[k],Math.max(p[k],q[k]));
    all.push(p)
  }
  const peak=k=>Math.max(...all.map(x=>x[k]));
  const monitor={power_readings:all.length,peak_temp:peak('C'),peak_software:peak('W'),
        above_threshold:all.filter(x=>x.W>400).length,max_new_mixed:peak('new_mixed'),
        max_external:peak('external'),max_compute:peak('compute')};
  return {active,monitor}
}
