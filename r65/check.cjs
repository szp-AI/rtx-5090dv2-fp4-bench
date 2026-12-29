'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const z=require('node:zlib'),assert=require('node:assert/strict');
const R=fs.existsSync(path.resolve(__dirname,'../r61'))?path.resolve(__dirname,'..'):path.resolve(__dirname,'../release');
const read=(...p)=>fs.readFileSync(path.join(...p));
const sum=a=>a.reduce((s,t)=>s+t,0);
const hex=b=>crypto.createHash('sha256').update(b).digest('hex');
function sort(x){return Array.isArray(x)?x.map(sort):x&&typeof x==='object'?
 Object.fromEntries(Object.keys(x).sort().map(k=>[k,sort(x[k])])):x}
const encode=o=>JSON.stringify(sort(o));
const anchors={r61:'1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542',
 r62:'1491193969d6103672e55745881abdb60cb178e24a163955326f2cf6002157f7',
 r63:'31f3e01622183d4ce6a7de967240aba4ffd37173a2974691ec749d5d946da01f'};
for(const [dir,h] of Object.entries(anchors)){
 const b=read(R,dir,'SHA256SUMS');assert.equal(hex(b),h);
 for(const line of String(b).trimEnd().split('\n')){
  const [sha,f]=line.split('  ');assert.equal(f,path.basename(f));assert.equal(hex(read(R,dir,f)),sha);
 }
}
const powerFile=path.join(R,'r64','power_interval.cjs');
assert.equal(hex(read(powerFile)),'f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
const {compare}=require(powerFile);
const {auditMeter}=require(path.join(R,'r61','independent.cjs'));
const tags=['q0','c8x64','p16t0321u32','xv32O3'],modes=['none','M','W','P','I','S'];
const work=510n*128n*64n*65536n*128n*2n;
const per=Number(work/32768n),words=510*128*64;
const pref=['sm__cycles_elapsed.sum','sm__cycles_active.sum','sm__inst_executed_pipe_tensor.sum','smsp__warps_eligible.sum'];
const extra={W:'smsp__warps_active.sum',M:'smsp__warps_issue_stalled_math_pipe_throttle.sum',
 P:'sm__pipe_tensor_cycles_active.sum',I:'sm__issue_active.sum',S:'smsp__warps_issue_stalled_short_scoreboard.sum'};
const metrics=Object.fromEntries(modes.map(x=>[x,x==='none'?[]:[...pref,extra[x]]]));
function design(){
 const a=JSON.parse(read(R,'r61','host.json')),b=JSON.parse(read(R,'r62','targets.json')),c=JSON.parse(read(R,'r63','targets24.json'));
 const arms={};
 for(const [i,k] of tags.entries()){
    const r=[a,a,b,c][i].arms[k],w=r.grid*r.nt/32,width=[16,4,12,24][i];
    assert.equal(w*width*65536,per);assert.equal(r.reg,[134,40,116,190][i]);
    arms[k]={...r,width,warps:w};
 }
 for(const t of [b,c])assert.equal(t.arms.q0.image,arms.q0.image);
 const order=[],seen=new Set(),pairs=new Set();
 for(const [i,s] of ['0123','0132','0213','0231','0312','0321'].entries()){
   const seq=[];
   for(let j=0;j<4;j++){
     const row=(s+s).slice(j,j+4);seen.add(row);
     for(const k of row)seq.push(tags[Number(k)]);
   }
   const v=[0,1,-1,2,-2,3].map(n=>modes[(i+n+6)%6]);
   for(let j=1;j<6;j++)pairs.add(v[j-1]+'/'+v[j]);
   for(const mode of v)order.push({index:i+3,mode,tags:seq});
 }
 assert.equal(seen.size,24);assert.equal(pairs.size,30);
 return {arms,order,metrics,dependencies:anchors,words,ops:Number(work),instructions:per,
  range_helper_lf:'8114be9368ffa02a3eec990de07f2891dfd7638478791ba6655c7a1bf9c1a660',
  data:a.inputs,profiling_only:true,continuous_test:false};
}
const plan=design(),pin=hex(encode(plan));
function near(x,y){assert(Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<=Math.max(1,Math.abs(x))*1e-12)}
function labels(group){
 return group.tags.map((k,i)=>'x'+String(i).padStart(2,'0')+'_'+k+'_'+group.index+'_'+i);
}
function audit(d,out=null){
 assert.deepEqual(Object.keys(d).sort(),
 'client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity'.split(' ').sort());
 assert.equal(d.complete,true);
 assert.equal(d.plan,pin);
 const sources={};
 for(const n of ['design.py','device65.py','analyse.py','clients.py'])sources[n]=hex(read(__dirname,n));
 assert.deepEqual(d.code,sources);
 assert.deepEqual(Object.keys(d.device_capacity).sort(),[...tags].sort());
 assert(Number.isSafeInteger(d.availability_bytes)&&d.availability_bytes>0&&d.availability_bytes<2**24);
 for(const size of [d.host_sizes,d.device_sizes]){
    assert.deepEqual(Object.keys(size).sort(),modes.slice(1).sort());
    assert(Object.values(size).every(v=>Number.isSafeInteger(v)&&v>0));
 }
 for(const t of tags){
   const n=d.device_capacity[t],a=plan.arms[t];
   assert(Number.isSafeInteger(n)&&n>0&&n*170>=a.grid&&n*a.nt<=1536&&n*a.reg*a.nt<=65536);
   if(out)assert.equal(out.capacities_warps[t],n*a.nt/32);
 }
 assert.equal(d.groups.length,36);assert.equal(d.rows.length,588);
 let total=0,points=0,tail=0,bad=0;
 const buckets={};
 function visit(tag,index,slot,phase,mode,q){
   const r=d.rows[total++];
   assert.deepEqual([r.phase,r.tag,r.index,r.slot],[phase,tag,index,slot]);
   assert.deepEqual([r.errors,r.boundaries,r.words],[0,true,words]);
   assert(tail<r.include_start&&r.include_start<r.begin_ns&&r.begin_ns<r.end_ns&&r.end_ns<r.checked_ns);
   assert.equal(r.end_ns-r.begin_ns,r.wall_ns);
   assert(r.wall_ns<1400e6&&r.event_ns<1200e6&&r.include_start<1e11);tail=r.checked_ns;
   assert(Number.isSafeInteger(r.event_ns)&&r.event_ns>0);
   if(999*r.event_ns>1000*r.wall_ns+2e6)bad++;
   if(!mode)return;
   const id=mode+'/'+tag;
   (buckets[id]??=[]).push({row:r,counts:q});
 }
 for(let i=0;i<12;i++)visit(tags[i%4],Math.trunc(i/4),i%4,i<4?'layout':'warm');
 for(const [j,g] of plan.order.entries()){
   const k=g.mode,p=d.groups[j];
   if(k==='none'){
     assert.equal(p,null);for(const [idx,t] of g.tags.entries())visit(t,g.index,idx,'plain',k,null);
     continue;
   }
   assert.deepEqual([p.manual,p.dropped,p.passes],[true,0,1]);
   assert.deepEqual(p.metrics,metrics[k]);assert.deepEqual(p.planned,labels(g));
   assert.equal(p.raw.length,16);assert.equal(p.event_ns.length,16);
   for(const [slot,name] of labels(g).entries()){
      const found=p.raw.filter(v=>v.name===name);
      assert.equal(found.length,1);
      const v=found[0].counters;
      assert.equal(v.length,5);assert(v.every(z=>Number.isFinite(z)&&z>=0&&z<2**53));
      assert(v[0]>=v[1]&&v[1]>0);assert.equal(v[2],per);
      assert.equal(d.rows[total].event_ns,p.event_ns[slot]);
      visit(g.tags[slot],g.index,slot,'profiled',k,v);points++;
   }
 }
 assert.equal(total,588);assert.equal(points,480);
 const {active,monitor}=auditMeter(d,['plain','profiled']);
 const flow=d.samples.flatMap((s,i)=>(s.retry_bad?[0,1,1,0]:[0,1]).map(step=>[i,step]));
 assert.deepEqual(flow,d.client_checks);
 for(const r of d.rechecks)assert(r[3].W>0&&r[4].W>0);
 const meter=compare(d.samples,d.rows[0].include_start,d.rows.at(-1).checked_ns);
 const gap=Math.max(...d.samples.slice(13,-1).map((s,i)=>s.e1_ns-d.samples[12+i].e0_ns));
 if(out){
  assert.equal(out.internal_gap_ns,gap);assert.equal(out.event_excess,bad);
  assert.equal(out.timing_usable,bad===0&&gap<=1e9&&meter.consistent!==false);
  assert.equal(out.paired_client_checks,flow.length/2);
  assert.deepEqual(out.electrical,meter);
  assert.deepEqual(out.profiling_coverage.active,active);
  for(const [name,n] of Object.entries(monitor))assert.equal(out.profiling_coverage[name],n);
  assert.equal(out.continuous_verdict,null);assert.equal(out.causal_interpretation,false);
  assert.equal(out.exact_tensor_count,points*per);assert.equal(out.all_words,total*words);
 }
 const records={};
 for(const [id,v] of Object.entries(buckets)){
    assert.equal(v.length,24);
    const [k,tag]=id.split('/');
    const wall=sum(v.map(z=>z.row.wall_ns)),event=sum(v.map(z=>z.row.event_ns));
    const checked=sum(v.map(z=>z.row.checked_ns-z.row.include_start));
    let o={n:v.length,wall_ns:wall,event_ns:event,checked_ns:checked};
    for(const [key,time] of [['event_TOPS',event],['wall_TOPS',wall],['with_checks_TOPS',checked]])
        o[key]=Number(work*24n)/(1000*time);
    if(k!=='none'){
      const [e,a,t,r,x]=metrics[k].map((_,i)=>sum(v.map(z=>z.counts[i])));
      Object.assign(o,{elapsed:e,active:a,tensor:t,eligible:r,extra:x,active_fraction:a/e,
                         T_A:t/a,T_E:t/e,R_A:r/a,X_A:x/a,R_T:r/t,X_T:x/t});
      const ratios=v.map(z=>z.counts[2]/z.counts[1]).sort((x,y)=>x-y);
      o.T_A_median=(ratios[11]+ratios[12])/2;
      if(out)assert.deepEqual(out.results[k][tag].T_A_range,[ratios[0],ratios.at(-1)]);
      if(k==='W'&&x)o.R_W=r/x;
    }
    records[id]=o;
 }
 if(out){
    assert.equal(out.range_count,points);
    for(const [id,v] of Object.entries(records)){
       const [mode,tag]=id.split('/'),a=out.results[mode][tag];
       for(const [key,x] of Object.entries(v))near(x,a[key]);
       for(const clock of ['wall_ns','event_ns'])near(v[clock]/records['none/'+tag][clock],a[clock+'_vs_plain']);
       if(mode!=='none')near(v.T_A/records[mode+'/q0'].T_A,a.T_A_vs_q0);
    }
 }
 return {groups:36,launches:total,counters:points,words:total*words,qualified:null};
}
module.exports={plan,pin,audit};
if(require.main===module){
 if(process.argv[2]==='--test'){
    const {synthetic,fixture:d}=JSON.parse(fs.readFileSync(0,'utf8'));assert.equal(synthetic,true);
    const ok=audit(d);let stop=0;
    function fault(obj,k,v){
       const old=obj[k];obj[k]=v;assert.throws(()=>audit(d));obj[k]=old;stop++;
    }
    for(const [j,g] of d.groups.entries())if(g){
       fault(g,'dropped',1);fault(g,'passes',2);fault(g.raw[1],'name',g.raw[0].name);
       for(const q of g.raw)fault(q.counters,2,per-1);
    }
    for(const t of tags){fault(d.device_capacity,t,0);fault(d.device_capacity,t,plan.arms[t].blocks+1)}
    fault(d,'complete',false);fault(d.rows[0],'errors',1);fault(d.rows.at(-1),'boundaries',false);
    fault(d,'client_checks',d.client_checks.slice(0,-1));fault(d.client_checks,20,[10,1]);
    fault(d.rows[0],'event_ns',0);fault(d.samples[16],'W',0);
    console.log('Synthetic',ok.launches,'launches,',stop,'rejected cases.');
 }else if(process.argv.length===2){
    console.log(JSON.stringify({plan_sha256:pin,groups:plan.order.length,per_launch:per}));
 }else{
    assert.equal(process.argv.length,4);
    const b=fs.readFileSync(process.argv[2]),o=JSON.parse(fs.readFileSync(process.argv[3]));
    assert.equal(o.source_sha256,hex(b));
    console.log(JSON.stringify(audit(JSON.parse(z.gunzipSync(b)),o)));
 }
}
