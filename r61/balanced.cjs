// Independent reconstruction of the two-by-two transition experiment.
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {gunzipSync}=require('node:zlib'),{replay,auditMeter}=require('./independent.cjs');
const file=f=>fs.readFileSync(path.join(__dirname,f)),sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const raw=file('paired_host.json'),plan=JSON.parse(raw),base=JSON.parse(file('host.json')),tags=['q0','q0_repeat','pick','pick_repeat'];
assert.equal(sha(raw),'482950f7063915969afcbf9560b58e38d8fbfb5b3d9a4159ea1e4caaf5b33745');
assert.equal(plan.screen_plan,sha(file('host.json')));
assert.equal(plan.device_run,false);assert.equal(plan.inputs.device_run,false);
const seeds=plan.inputs.seeds;
assert.equal(new Set([...seeds,...base.inputs.seeds]).size,18);
assert.equal(seeds.length,9);
assert.equal(new Set(plan.inputs.samples.map(v=>v.output_sha256)).size,9);
for(const [i,s] of plan.inputs.samples.entries()){
  assert.equal(s.words,4177920);assert.equal(s.errors,0);assert.equal(s.rounds,i?32768:1)
}
const byHash=[1,2,3,4,5,6,7,8].sort((a,b)=>sha('pair|'+seeds[a])<sha('pair|'+seeds[b])?-1:1);
const steps=[['layout',0,0,'q0',1],['layout',0,0,'pick',1]];
const count=new Map(),globalSeats=new Map();
function inc(m,...keys){const k=keys.join('|');m.set(k,(m.get(k)||0)+1)}
const cand=t=>t.startsWith('pick');
for(const [k,j] of byHash.entries()){
  const labels=Array.from({length:4},(_,i)=>tags[((i+k)%4)^(k>=4?1:0)]);
  for(const side of [0,1]){
    const seq=side?[...labels].reverse():labels;
    steps.push(['primer',j,side,seq[3],4]);
    const hits=new Set();
    for(let pos=0;pos<4;pos++){
      const x=seq[pos],prev=cand(seq[(pos+3)%4]),to=cand(x);
      steps.push(['paired',j,side,x,4]);
      hits.add(Number(prev)*2+Number(to));
      inc(count,side,x,pos);inc(globalSeats,side,pos,prev,to)
    }
    assert.equal(hits.size,4)
  }
}
assert.deepEqual(steps,plan.schedule);
for(const m of [count,globalSeats]){assert.equal(m.size,32);assert([...m.values()].every(x=>x===2))}
assert.equal(steps.length,82);
const ops=4177920n*2n*128n*65536n;
const close=(a,b)=>assert(Number.isFinite(a)&&Math.abs(a-b)<1e-12*Math.max(1,Math.abs(b)));
function group(x,sel,t){
  const q=sel.filter(r=>!cand(r.label)),w=sel.filter(r=>cand(r.label));
  assert.equal(q.length,w.length);assert(q.length>0);
  const sum=arr=>arr.reduce((n,r)=>n+BigInt(r[t]),0n);
  const a=sum(q),b=sum(w),n=BigInt(4*q.length),work=ops*n;
  assert.deepEqual(x.ns,[Number(a),Number(b)]);assert.equal(x.count_each,Number(n));
  close(x.control,Number(work)/Number(1000n*a));close(x.picked,Number(work)/Number(1000n*b));close(x.ratio,Number(a)/Number(b));
  assert.equal(x.relative,25000n*a>25561n*b);
  assert.equal(x.absolute,100n*work>231178n*1000n*b);
  assert.equal(x.fine,10000n*work>23117824n*1000n*b);
  assert.equal(x.at_target,work>=3352n*1000n*b);
  assert.equal(x.signal,x.relative||x.absolute)
}
function verify(primary,link,secondary){
  const original=replay(primary),d=secondary,z=d.summary;
  assert.equal(d.pick,original.selected);assert.equal(d.input_contract,sha(raw));
  assert.equal(d.screen_sha256,link);
  assert(d.complete===true&&d.seen===true&&d.after_release===true&&d.final_check===true);
  for(const f of ['protocol.py','preflight.py','device.py','observer.py','balance.py','paired_device.py'])
    assert.equal(d.code[f],sha(file(f)));
  for(const t of ['q0',d.pick])assert.equal(d.device_capacity[t],primary.device_capacity[t]);
  assert.equal(d.rows.length,82);let cutoff=0;
  const measured=[];
  for(const [i,r] of d.rows.entries()){
    const [phase,n,s,t,num]=steps[i];
    assert.deepEqual([r.phase,r.index,r.side,r.label,r.count,r.tag],[phase,n,s,t,num,cand(t)?d.pick:'q0']);
    assert.equal(r.words,num*4177920);assert.equal(r.errors,0);assert.equal(r.boundaries,true);
    assert(cutoff<=r.include_start&&r.include_start<=r.begin_ns&&r.begin_ns<r.end_ns&&r.end_ns<r.checked_ns);
    assert.equal(r.wall_ns,r.end_ns-r.begin_ns);cutoff=r.checked_ns;
    assert(r.wall_ns<1400000000&&r.event_ns>0&&r.event_ns<1200000000);
    if(phase==='paired')measured.push({...r,same:r.tag===d.rows[i-1].tag,position:measured.length%4})
  }
  assert.equal(z.words,4177920*322);assert.equal(z.launches,322);assert.equal(z.scored_launches,256);
  assert.equal(z.qualification,false);assert.equal(measured.length,64);
  const clockTests=[];
  for(const t of ['wall_ns','event_ns']){
    const series=z.timers[t];assert.equal(series.length,3);
    for(const [i,s] of [0,1,null].entries()){
      const items=measured.filter(v=>s===null||v.side===s),v=series[i];
      assert.equal(v.side,s);group(v.all,items,t);if(s!==null)clockTests.push(v.all);
      group(v.repeated,items.filter(y=>y.same),t);group(v.switched,items.filter(y=>!y.same),t);
      for(let j=0;j<4;j++)group(v.positions[j],items.filter(y=>y.position===j),t);
      for(let j=1;j<=8;j++)group(v.inputs[j-1],items.filter(y=>y.index===j),t);
      for(const key of tags)assert.equal(v.by_label[key],items.reduce((n,y)=>n+(key===y.label?y[t]:0),0));
      close(v.q0_ratio,v.by_label.q0/v.by_label.q0_repeat);
      close(v.pick_ratio,v.by_label.pick/v.by_label.pick_repeat);
    }
  }
  assert.equal(z.signal,clockTests.some(w=>w.signal));assert.equal(z.all_directions,clockTests.every(w=>w.signal));
  assert.equal(z.target_all,clockTests.every(w=>w.at_target));
  const {active,monitor}=auditMeter(d,['paired']);
  return {selected:d.pick,signal:z.signal,all_directions:z.all_directions,qualified:false,active,monitor,history:lagTable(d.rows)}
}
function lagTable(rows){
  const all=[];
  for(let depth=1;depth<=5;depth++){
    const sides=[];
    for(const side of [0,1]){
      const groups=new Map(),patterns={};
      const recent=new Map();
      for(const r of rows){
        const tag=Number(cand(r.label));
        const past=recent.get(r.index)??'-'.repeat(depth);
        recent.set(r.index,(past+tag).slice(-depth));
        if(r.phase!=='paired'||r.side!==side)continue;
        const name=past+tag;
        patterns[name]=(patterns[name]??0)+1;
        const key=r.index+':'+past;
        if(!groups.has(key))groups.set(key,new Map());
        const g=groups.get(key);
        assert(!g.has(tag));g.set(tag,r);
      }
      const pairs=[...groups.values()].filter(g=>g.size===2);
      const timers={};
      for(const timer of ['wall_ns','event_ns']){
        const ns=[0,1].map(k=>pairs.reduce((a,g)=>a+g.get(k)[timer],0));
        timers[timer]={ns,ratio:pairs.length?ns[0]/ns[1]:null};
      }
      sides.push({side,patterns,cells:groups.size,pairs:pairs.length,
        batches_outside_pairs:32-2*pairs.length,timers});
    }
    assert.deepEqual(sides.map(v=>v.pairs),[[16,16],[0,8],[0,4],[0,4],[0,0]][depth-1]);
    all.push({depth,sides});
  }
  return all
}
function checkMeter(){
  const fixture=JSON.parse(fs.readFileSync(0,'utf8'));
  assert.equal(fixture.synthetic,true);assert.equal(fixture.cases.length,2);
  let rejected=0;
  for(const [i,d] of fixture.cases.entries()){
    assert.equal(d.checkpoints.length,i?179:215);
    const measure=()=>auditMeter(d,i?['paired']:['screen','holdout']).monitor;
    const reject=()=>{assert.throws(measure);rejected++};
    const x=d.samples[14];
    x.W=456.25;
    const ref=measure();
    assert.equal(ref.peak_software,456.25);assert.equal(ref.above_threshold,2);
    for(const obj of [x,d.rechecks[0][3],d.rechecks[0][4]]){
      for(const key of Object.keys(obj)){
        const saved=obj[key];
        delete obj[key];reject();
        for(const bad of [null,'0',false,-1]){obj[key]=bad;reject()}
        obj[key]=saved;
      }
      for(const [key,bad] of [['unexpected',0],['C',62.5],['util',1.5],['clock',100000],['flags',2**53],
        ['new_mixed',.1],['W',2000],['flags',64],['compute',.5],['external',36]]){
        const saved={...obj};
        obj[key]=bad;reject();
        delete obj[key];Object.assign(obj,saved);
      }
    }
    assert.deepEqual(measure(),ref);
  }
  assert.equal(rejected,500);
  console.log('Synthetic monitor cases rejected:',rejected);
}
if(require.main===module){
  if(process.argv.length===3&&process.argv[2]==='--test-meter')checkMeter();
  else if(process.argv.length===2)console.log('Plan only. 16 primer batches, 64 scored, two layout checks.');
  else{
    assert.equal(process.argv.length,4);
    const a=fs.readFileSync(process.argv[2]),b=fs.readFileSync(process.argv[3]);
    console.log(JSON.stringify(verify(JSON.parse(gunzipSync(a)),sha(a),JSON.parse(gunzipSync(b)))))
  }
}
module.exports={verify};
