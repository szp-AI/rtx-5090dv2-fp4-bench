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
for(const [dir,h] of Object.entries({...anchors,r65:'d6b08612aa6c132d644aeee5bf79e39423edcdbbf25276089f817708991f3fb9'})){
 const b=read(R,dir,'SHA256SUMS');assert.equal(hex(b),h);
 for(const line of String(b).trimEnd().split('\n')){
  const [sha,f]=line.split('  ');assert.equal(f,path.basename(f));assert.equal(hex(read(R,dir,f)),sha);
 }
}
const powerFile=path.join(R,'r64','power_interval.cjs');
assert.equal(hex(read(powerFile)),'f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
const {compare}=require(powerFile);
const {auditMeter}=require(path.join(R,'r61','independent.cjs'));
const tags=['q0','c8x64','p16t0321u32','xv32O3'],modes=['off','E','EAT','EATRW','EATRB','EATRI'];
const work=510n*128n*64n*65536n*128n*2n;
const per=Number(work/32768n),words=510*128*64;
const pref=['sm__cycles_elapsed.sum','sm__cycles_active.sum','sm__inst_executed_pipe_tensor.sum','smsp__warps_eligible.sum'];
const byLetter={E:pref[0],A:pref[1],T:pref[2],R:pref[3],I:'sm__issue_active.sum',
 W:'smsp__warps_active.sum',B:'smsp__warps_issue_stalled_barrier.sum'};
const metrics=Object.fromEntries(modes.map(x=>[x,x==='off'?[]:[...x].map(k=>byLetter[k])]));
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
  data:a.inputs,profiling_only:true,continuous_test:false,
  r65:'d6b08612aa6c132d644aeee5bf79e39423edcdbbf25276089f817708991f3fb9',
  side_order:['before','middle','after'],comparison:'center over arithmetic mean of same-position flanks',
  endpoints:['event_ns','wall_ns'],baseline:'off',rank_by:'event_ns',
  eligibility:'complete, all clocks and guards, event bounds and energy independent',samples_per_cell:4,blocks:36};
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
 for(const n of ['plan71.py','run71.py','study71.py'])sources[n]=hex(read(__dirname,n));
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
 assert.equal(d.groups.length,36);assert.equal(d.rows.length,1740);
 let total=0,points=0,tail=0,bad=0;
 const triples=[];let tensor=0;
 function visit(tag,index,slot,phase){
   const r=d.rows[total++];
   assert.deepEqual([r.phase,r.tag,r.index,r.slot],[phase,tag,index,slot]);
   assert.deepEqual([r.errors,r.boundaries,r.words],[0,true,words]);
   assert(tail<r.include_start&&r.include_start<r.begin_ns&&r.begin_ns<r.end_ns&&r.end_ns<r.checked_ns);
   assert.equal(r.end_ns-r.begin_ns,r.wall_ns);
   assert(r.wall_ns<1400e6&&r.event_ns<1200e6&&r.include_start<1e11);tail=r.checked_ns;
   assert(Number.isSafeInteger(r.event_ns)&&r.event_ns>0);
   if(999*r.event_ns>1000*r.wall_ns+2e6)bad++;
   return r;
 }
 for(let i=0;i<12;i++)visit(tags[i%4],Math.trunc(i/4),i%4,i<4?'layout':'warm');
 for(const [j,g] of plan.order.entries()){
   const k=g.mode,p=d.groups[j];
   const outer=()=>g.tags.map((t,i)=>visit(t,g.index,i,'plain'));
   const a=outer(),b=[];
   if(k==='off'){
     assert.equal(p,null);b.push(...outer());
   }else{
     assert.deepEqual(Object.keys(p).sort(),'dropped event_ns manual metrics passes planned raw'.split(' ').sort());
     assert.deepEqual([p.manual,p.dropped,p.passes],[true,0,1]);
     assert.deepEqual(p.metrics,metrics[k]);assert.deepEqual(p.planned,labels(g));
     assert.equal(p.raw.length,16);assert.equal(p.event_ns.length,16);
     for(const [slot,name] of labels(g).entries()){
       const hits=p.raw.filter(v=>v.name===name);assert.equal(hits.length,1);
       const v=hits[0].counters;
       assert.deepEqual(Object.keys(hits[0]).sort(),['counters','name']);
       assert.equal(v.length,k.length);assert(v.every(z=>Number.isFinite(z)&&z>=0&&z<2**53));
       assert(v[0]>0);
       if(v.length>=3){assert(v[0]>=v[1]&&v[1]>0);assert.equal(v[2],per);tensor++}
       if(v.length>3)assert(v[3]>0);
       if(k==='EATRW')assert(v[4]>=v[3]);
       assert.equal(d.rows[total].event_ns,p.event_ns[slot]);
       b.push({...visit(g.tags[slot],g.index,slot,'profiled'),...Object.fromEntries([...k].map((l,i)=>[l,v[i]]))});points++;
     }
   }
   const c=outer();
   for(let i=0;i<16;i++)triples.push({mode:k,tag:g.tags[i],input:g.index,t:[a[i],b[i],c[i]]});
 }
 assert.equal(tensor,384);
 assert.equal(total,1740);assert.equal(points,480);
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
  assert.deepEqual(out.coverage.active,active);
  for(const [name,n] of Object.entries(monitor))assert.equal(out.coverage[name],n);
  assert.equal(out.continuous_verdict,null);assert.equal(out.causal_interpretation,false);
  assert.equal(out.exact_tensor_count,tensor*per);assert.equal(out.words,total*words);
 }

 function mid(l){l=[...l].sort((a,b)=>a-b);assert(l.length&&l.length%2===0);return (l[l.length/2-1]+l[l.length/2])/2}
 function pool(v,m){
   const t=sum(v.map(a=>a.event_ns)),n=v.length;
   let obj={event_ns:t,wall_ns:sum(v.map(a=>a.wall_ns)),n,event_TOPS:Number(work*BigInt(n))/(1000*t)};
   if(m==='off')return obj;
   const q=Object.fromEntries([...m].map(k=>[k,sum(v.map(a=>a[k]))]));
   obj.counts=q;obj.E_per_SM_event_us=q.E/(.17*t);
   if(m.includes('A'))Object.assign(obj,{T_A:q.T/q.A,A_E:q.A/q.E,T_E:q.T/q.E});
   if(m.includes('R')){
      for(const k of ['R',m.at(-1)]){
       obj[k+'_A']=q[k]/q.A;obj[k+'_T']=q[k]/q.T;
      }
      if(q.W)obj.R_W=q.R/q.W;
   }
   return obj;
 }
 function contrast(items,key){
   const s=[0,1,2].map(i=>sum(items.map(({t})=>t[i][key]))),[b,m,a]=s,n=items.length;
   return {n,sum_ns:s,middle_ratio:m/((a+b)*.5),drift_ratio:a/b,
    middle_TOPS:Number(work*BigInt(n))/1000/m,outer_TOPS:Number(work*BigInt(2*n))/1000/(a+b),
    paired_median_delta_ns:mid(items.map(({t})=>t[1][key]-(t[0][key]+t[2][key])/2)),
    slower_both:items.filter(({t})=>t[1][key]>t[0][key]&&t[1][key]>t[2][key]).length};
 }
 function ranges(cells,mode){
   const high={},equal={},lo=[],hi=[],gaps=[];let ties=0;
   for(const cell of cells){
     assert.equal(cell.length,4);const q=[...cell].sort((a,b)=>a.event_ns-b.event_ns);
     if(q[1].event_ns===q[2].event_ns)ties++;
     const x=q.slice(0,2),y=q.slice(2);lo.push(...x);hi.push(...y);
     const a=pool(x,mode),b=pool(y,mode);
     gaps.push(b.event_ns/a.event_ns-1);
     for(const k of Object.keys(a))if(!['counts','n'].includes(k)){
        high[k]=(high[k]||0)+Number(a[k]<b[k]); equal[k]=(equal[k]||0)+Number(a[k]===b[k]);
     }
   }
   return {cells:cells.length,cutoff_ties:ties,fast:pool(lo,mode),slow:pool(hi,mode),
    median_gap:mid(gaps),slow_higher:high,equal};
 }
 function same(x,y){
   if(typeof x==='number'){if(Number.isSafeInteger(x))assert.equal(x,y);else near(x,y)}
   else{
     assert.equal(Array.isArray(x),Array.isArray(y));assert.deepEqual(Object.keys(x).sort(),Object.keys(y).sort());
     for(const k of Object.keys(x))same(x[k],y[k]);
   }
 }
 const plain=[],target=[],common=[],by_mode={},base={};
 for(const mode of modes){
   const g=triples.filter(r=>r.mode===mode);assert.equal(g.length,96);
   const cells=[],pooled=pool(g.map(r=>r.t[1]),mode),by_kernel={},contrasts={};
   for(const tag of tags){
      const v=g.filter(r=>r.tag===tag);
      by_kernel[tag]={contrast:contrast(v,'event_ns'),pooled:pool(v.map(r=>r.t[1]),mode)};
      for(let i=3;i<=8;i++){
         const h=v.filter(r=>r.input===i);assert.equal(h.length,4);
         for(let j of [0,1,2]){
            const w=h.map(r=>r.t[j]);
            if(j===1)cells.push(w);
            if(j!==1||mode==='off')plain.push(w);else{target.push(w);if(mode.includes('T'))common.push(w)}
         }
      }
   }
   for(const k of ['event_ns','wall_ns']){
      const v=contrast(g,k);
      v.per_input=[3,4,5,6,7,8].map(i=>contrast(g.filter(r=>r.input===i),k).middle_ratio);
      if(mode==='off')base[k]=v;
      v.adjusted=v.middle_ratio/base[k].middle_ratio;
      v.adjusted_per_input=v.per_input.map((a,i)=>a/base[k].per_input[i]);
      v.greater_than_off=v.adjusted_per_input.filter(r=>r>1).length;
      v.median_adjusted=mid(v.adjusted_per_input);contrasts[k]=v;
   }
   by_mode[mode]={pooled,by_kernel,contrast:contrasts,ranked:ranges(cells,mode)};
 }
 const result={by_mode,plain:ranges(plain,'off'),profiled:ranges(target,'E'),common_T:ranges(common,'EAT')};
 if(out){
   assert.equal(out.range_count,points);assert.equal(out.exact_tensor_ranges,tensor);
   same(result,out.results);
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
       for(const q of g.raw)if(q.counters.length>=3)fault(q.counters,2,per-1);else fault(q.counters,0,0);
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
