'use strict';
const fs=require('node:fs'),c=require('node:crypto'),path=require('node:path'),z=require('node:zlib'),ok=require('node:assert/strict');
const read=f=>fs.readFileSync(path.resolve(__dirname,f)),sha=b=>c.createHash('sha256').update(b).digest('hex');
const root=fs.existsSync(path.resolve(__dirname,'../r65'))?'../':'../release/';
const same=ok.deepEqual,nat=v=>Number.isSafeInteger(v)&&v>=0,exact=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
const fields=(d,q)=>same(Object.keys(d).sort(),q.split(' ').sort());
const rowsum=v=>v.reduce((s,t)=>s+t,0);
const folded=xs=>xs[0].map((_,i)=>{let a=rowsum(xs.map(q=>q[i]));ok(nat(a));return a});
const pin=(k,h)=>{const b=read(k);ok.equal(sha(b),h);return b};
const norm=v=>Array.isArray(v)?v.map(norm):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,norm(v[k])])):v;
function near(q,v){
 if(typeof q==='number'&&!Number.isSafeInteger(q)){
    ok(Number.isFinite(v)&&Math.abs(q-v)<=1e-12*Math.max(1,Math.abs(q)));return;
 }
 if(q===null||typeof q!=='object'){ok.equal(q,v);return}
 same(Object.keys(q).sort(),Object.keys(v).sort());for(let k of Object.keys(q))near(q[k],v[k]);
}
const check=key=>sha(JSON.stringify(norm(key))),range=n=>Array.from({length:n},(_,i)=>i);
const names=['sm__cycles_elapsed','sm__cycles_active','sm__inst_executed_pipe_tensor','sm__inst_issued'];
const r65='d6b08612aa6c132d644aeee5bf79e39423edcdbbf25276089f817708991f3fb9';
const r75='4796013704d116eb441b8f6b32b885bd5958770a400c1ce4a114e577c9b49821';
const r102='7928dc923ddb56d1cfe67d644760246d4c13721e780e45b1961bc867cd72add7';
for(const [k,h] of [[65,r65],[75,r75],[102,r102]]){
   const dir=root+'r'+k+'/';
   const list=pin(dir+'SHA256SUMS',h);
   for(let s of list.toString().trimEnd().split('\n')){
      const [h,k]=s.split('  ');same(path.basename(k),k);pin(dir+k,h);
   }
}
const marker=require(root+'r75/check75.cjs'),logic=require(root+'r102/match102.cjs');
const warps=8160,unit=1048576,total=warps*unit,credit=32768,goal=3352000;
const tags=['t2','u2','b2','s2'],slabs=[[1,10],[10,25],[25,50],[50,75],[75,90],[90,99]];
const config=JSON.parse(read(root+'r75/plan75.json')),images=JSON.parse(read(root+'r75/images75.json')).images;
const refs=JSON.parse(read(root+'r67/inputs67.json')).packed.map(r=>r.slice(0,2));
function plan(){
   const schedule=[];
   for(let j of [0,1])tags.forEach((k,i)=>schedule.push([j?'warm':'layout',j,-1,i,k]));
   const orders=[];
   for(let x of [1,2,3])for(let y of [1,2,3])if(x!==y)orders.push([0,x,y,6-x-y]);
   for(let c of range(4))for(let j of range(6)){
      const d=(j+c)%6;
      for(let [pos,offset] of orders[d].entries()){
         for(let i of range(3))schedule.push([i===1?'pm':'plain',d+2,c,3*pos+i,tags[(c+offset)%4]]);
      }
   }
   return {r65,r75,r102,program:images.paired.image,helper:'d8bec627d1a8b796e13dce4bda5fe8e45094c4005df1f56372c2ee5550f2b52e',
     arms:Object.fromEntries(tags.map(k=>[k,config.arms[k]])),schedule,shot_assignments:config.assignments,
     metrics:names.map(k=>k+'.sum'),period:160000,max_period:512000,duration_ms:165,
     tensor:total,ops:credit*total,shots:4,words:16711680,warps,tensor_each:unit,first_validated:true,
     pm_rows:96,paired_rows:192,quantile_rule:'lower half floor, upper half reflected',
     slabs,start_windows:[500000,900000,1000000,2000000,5000000,10000000,15000000,20000000],pads:[0,1024,16000],
     slow_ns:127000000,continuous:null,trigger:'GPU_TIME_INTERVAL',frequency_control:false,
     primary:'t2 and u2 paired measurements',secondary:'b2 and s2 paired measurements'};
}
const q=plan(),id=check(q);same(id,'22757963573b131c5905d9f552e5764ef14b649197d6b9906e2321456afec41a');
function verifyRows(rows){
 same(rows.length,296);
 let end=0;
 for(let [i,v] of rows.entries()){
   fields(v,'phase index side pos tag count launches grid mode warps markers include_start begin_ns end_ns checked_ns wall_ns event_ns with_checks_ns words errors boundaries');
   same([v.phase,v.index,v.side,v.pos,v.tag],q.schedule[i]);
   const mode=q.arms[v.tag][4];
   same([v.count,v.launches,v.grid,v.warps,v.mode,v.words,v.errors,v.boundaries],[4,1,4080,2,mode,q.words,0,true]);
   for(let t of [v.include_start,v.begin_ns,v.end_ns,v.checked_ns]){ok(nat(t)&&t>end);end=t}
   same(v.wall_ns,v.end_ns-v.begin_ns);same(v.with_checks_ns,v.checked_ns-v.include_start);
   ok(v.include_start<110e9&&v.checked_ns<116e9&&v.wall_ns<14e8&&nat(v.event_ns)&&v.event_ns>0&&
      v.event_ns<12e8&&999*v.event_ns<=1000*v.wall_ns+2e6);
   if(mode<2)same(v.markers,null);
   else marker.replay(2,v.markers,mode===3,v.event_ns,v.wall_ns);
 }
}
// For each job in deadline order use the earliest bin with room.
// This generates a numerical certificate checked separately in reverse.
function construct(parts,edges,values,l,h){
  const order=parts.map(([s,e],i)=>[e,s,i]).sort((a,b)=>a[0]-b[0]||a[2]-b[2]);
  const left=values.slice(),buckets=values.map(()=>[]);
  for(const [e,s,j] of order){
     let lo=0,hi=values.length;
     while(lo<hi){
        let m=(lo+hi)>>1;
        if(edges[m+1]>=s+h)hi=m;else lo=m+1;
     }
     let n=unit;
     for(let i=lo;n&&i<values.length&&edges[i]<=e+l;i++){
        let amount=Math.min(n,left[i]);
        if(amount){buckets[i].push([i,j,amount]);left[i]-=amount;n-=amount}
     }
     ok(!n);
  }
  const a=buckets.flat();
  const raw=Buffer.alloc(12*a.length);
  for(const [i,row] of a.entries())row.forEach((v,j)=>raw.writeUInt32LE(v,i*12+j*4));
  const cert={digest:sha(raw),links:a.length,mass:total};
  logic.verify(parts,edges,values,unit,l,h,a,cert);
  return cert;
}
function align(r,t,v){
 if(r.mode<2)return null;
 const data=z.inflateSync(Buffer.from(r.markers.data,'base64'),{maxOutputLength:warps*32+4080});
 same(sha(data),r.markers.sha);
 function get(i,j){
   let k=4080+warps*4*j+i;
   return data[k]+256*data[k+warps]+65536*data[k+2*warps]+16777216*data[k+3*warps];
 }
 const parts=range(warps).map(i=>[get(i,0),get(i,3)]);
 const rows=logic.make(parts,t,v,unit),info=logic.offsets(rows);
 const [l,h]=info.open_ns;
 info.exit_ns=Math.min(...range(warps).map(i=>get(i,2)));
 info.span_ns=r.markers.span_ns;
 info.until=null;info.allocation=null;
 if(l<h&&logic.reverse(parts,t,v,unit,l,h)){
    info.allocation=construct(parts,t,v,l,h);
    info.until=q.pads.map(z=>logic.anchored(rows,l,h,[...q.start_windows,info.exit_ns],credit,goal,z));
 }
 return info;
}
function counter(a){ok(Array.isArray(a)&&a.length===4&&a.every(nat))}
function decode(g,label){
 fields(g,'tag ordinal event_ns reversed initial reason overflow period grid cap bytes filled');
 ok(nat(g.ordinal)&&nat(g.event_ns));
 same([g.tag,g.reason,g.overflow,typeof g.reversed],[label,2,0,'boolean']);
 ok(tags.includes(label)&&[1536,1152,896,768,640,512,384,256,192,128,96,64].includes(g.cap));
 ok(nat(g.bytes)&&g.bytes>0&&g.bytes<=96*2**20&&g.filled===1+g.grid.length&&g.filled<g.cap&&g.filled>=64);
 same(g.period,Math.max(q.period,8000*Math.ceil(199500000/(8000*(g.cap-4)))));
 ok(g.period<=q.max_period);
 counter(g.initial);same(g.initial[2],0);
 const dt=[0],v=[],sums=g.initial.slice();
 let seen=-1,last=-1,empty=0,over=0,below=0;
 for(const [i,row] of g.grid.entries()){
   ok(nat(row[0])&&Math.abs(row[0]-g.period)<=128);
   counter(row.slice(1));dt.push(dt.at(-1)+row[0]);v.push(row[3]);
   for(let j=0;j<4;j++)sums[j]+=row[1+j];
   over+=row[2]>row[1];below+=row[4]<row[3];
   if(row[3]){
      if(seen>=0)empty+=i-last-1;else seen=i;
      last=i;
   }
 }
 same(sums[2],total);ok(sums.every(n=>nat(n)&&n));
 return {dt,v,sums,over,below,empty};
}
function one(g,r){
 same(r.phase,'pm');same(g.event_ns,r.event_ns);
 const {dt,v,sums,over,below,empty}=decode(g,r.tag);
 const rank=p=>p<=50?Math.floor(total*p/100):total-Math.floor(total*(100-p)/100);
 const intervals=slabs.map(([a,b])=>{
     let start=rank(a),stop=rank(b),mass=0,first=-1,last=-1;
     for(const [i,step] of v.entries()){
        mass+=step;
        if(mass>=start&&first<0)first=i;
        if(mass>=stop){last=i;break}
     }
     ok(first>=0&&first+1<last);
     const core=folded(g.grid.slice(first+1,last)),cover=folded(g.grid.slice(first,last+1));
     ok(core[0]&&core[2]&&core[3]<=stop-start&&cover[3]>=stop-start);
     return {percent:[a,b],crossing_bins:[first,last],instructions:stop-start,core,cover};
 });
 same(intervals[0].instructions,intervals.at(-1).instructions);
 return {index:r.index,tag:g.tag,pass_index:r.side,event_ns:r.event_ns,exact:true,first_inverted:g.reversed,
    period:g.period,bins:v.length,elapsed:dt.at(-1),total:sums,initial:g.initial,a_above_e:over,j_below_t:below,
    internal_empty:empty,alignment:align(r,dt,v),intervals};
}

function information(series,rows){
 const result={};
 for(let tag of tags){
    const sample=series.filter(x=>x.tag===tag),idx=series.flatMap((x,i)=>x.tag===tag?[8+3*i]:[]);
    const costs=range(3).map(d=>idx.map(i=>rows[i+d].event_ns)),checks={};
    same(sample.length,24);
    const marked=sample.filter(x=>x.alignment!==null);
    const n=marked.length,cert=marked.filter(x=>x.alignment.until!==null).length;
    for(let [desc,k] of Object.entries({time:0,elapsed_cycles:1,active_cycles:2,issued:4})){
       const a=checks[desc]=[0,0,0];
       for(const x of sample){
          const l=x.intervals[0],r=x.intervals.at(-1);
          let order=l.cover[k]<r.core[k]?0:r.cover[k]<l.core[k]?2:1;
          a[order]++;
       }
    }
    result[tag]={n:24,exposure_ns:costs.map(rowsum),pm_slower_than_both:idx.filter(i=>
        rows[i+1].event_ns>rows[i].event_ns&&rows[i+1].event_ns>rows[i+2].event_ns).length,
        above_127ms:costs.map(a=>a.filter(t=>t>q.slow_ns).length),ordered_comparisons:checks,
        marked:n,offset_certificates:cert,no_common_assignment:n-cert,body_empty:rowsum(sample.map(x=>x.internal_empty))};
 }
 return result;
}
function catalog(d){
 fields(d,'pm ranges');
 for(const r of Object.values(d)){
   fields(r,'count digest issued properties');
   ok(nat(r.count)&&exact(r.digest)&&r.count>r.issued.length&&r.issued.includes(names[3]));
   same([...new Set(r.issued)].sort(),r.issued);
   for(const s of r.issued)ok(typeof s==='string'&&/^[a-zA-Z0-9_]+$/.test(s)&&(s.includes('issued')||s.includes('tensor')&&s.includes('issue')));
   fields(r.properties,names.join(' '));
   for(const v of Object.values(r.properties)){
      fields(v,'description_digest unit_digest dimension_digest scope');
      ok([0,1].includes(v.scope));
      for(const k in v)if(k!=='scope')ok(exact(v[k]));
   }
 }
}
function capacity(d){
 fields(d.device_capacity,'q0 dynamic paired');
 fields(d.probe_capacity,'dynamic paired');
 for(const [k,n] of Object.entries(d.device_capacity)){
    const {nt,reg}=images[k];
    ok(nat(n)&&n>0&&nt*n<=1536&&reg*n*nt<=65536);
    if(k==='q0')continue;
    const cols=d.probe_capacity[k];
    fields(cols,'2 4');same(cols['4'],n);
    for(const w of [2,4]){
       const cap=cols[w];
       ok(nat(cap)&&cap>0&&cap*w<=48&&cap*w*32*reg<=65536);
    }
 }
}
function paired(d){
 const q=d.paired_queries, again=new Map(d.rechecks.map(r=>[r[0],r]));
 ok.equal(q.length,d.samples.length+again.size);
 let last=0,index=0,first=0,second=0,max=0,min=Infinity;
 function pair(j,lo,hi,badCount){
   const r=q[index++];
   ok(Array.isArray(r)&&r.length===10&&r.every(nat));
   const [i,mask,a,b,c,e,x,y,n,bad]=r;
   ok(i===j&&bad===badCount&&bad<=n&&n>=x&&n>=y&&n<=x+y);
   ok(lo<=a&&a<=b&&b<=c&&c<=e&&e<=hi&&e-a<250e6);
   ok(mask>0&&mask===(Number(x>0)|2*Number(y>0)));
   if(mask!==3)ok.equal(last,3);
   if(!x){ok(c-b>=90e6);second++}
   if(!y)first++;
   last=mask;max=Math.max(max,e-a);min=Math.min(min,n);
 }
 for(const [j,s] of d.samples.entries()){
   if(again.has(j)){
      const [,,number,a,b]=again.get(j);
      pair(j,a.census1_ns,a.power0_ns,number);
      pair(j,a.power1_ns+88e6,b.census0_ns,0);
   }else pair(j,s.start_ns,s.e0_ns,0);
 }
 ok.equal(index,q.length);
 return {polls:index,first_only:first,second_only:second,longest_ns:max,smallest_union:min};
}


function assess(b,j,fixture=false){
 const raw=z.gunzipSync(b,{maxOutputLength:256*1024*1024}),d=JSON.parse(raw);
 same(sha(b),j.sha256);
 if(fixture){same(d.fixture,true);delete d.fixture}
 fields(d,'plan code hardware_inputs host host_size catalog configuration rows profiles complete uploads final_inputs device_capacity probe_capacity samples seen final_check after_release checkpoints rechecks end_ns client_checks paired_queries');
 fields(j,'sha256 verified_pm matched_clocks marked series static_words counts_verified information summary_hash continuous gap_ns energy timing_usable samples paired paired_censuses device_capacity probe_capacity');
 same(d.complete,true);same(d.plan,id);same(j.continuous,null);
 same(d.code,Object.fromEntries(['plan103.py','measure103.py','align103.py','audit103.py'].map(k=>[k,sha(read(k))])));
 same(d.hardware_inputs,Object.fromEntries(['plan75.json','images75.json'].map(k=>[k,sha(read(root+'r75/'+k))])));
 same(d.uploads,refs);same(d.final_inputs,refs);
 capacity(d);same(j.device_capacity,d.device_capacity);same(j.probe_capacity,d.probe_capacity);
 for(let n of [d.host_size,d.configuration])ok(nat(n)&&n>0&&n<2**24);
 catalog(d.host);catalog(d.catalog);
 verifyRows(d.rows);
 same(d.profiles.length,96);
 const base=d.profiles[0],series=d.profiles.map((g,i)=>{
    same(g.ordinal,9+3*i);
    same([g.period,g.cap,g.bytes],[base.period,base.cap,base.bytes]);
    return one(g,d.rows[9+3*i]);
 });
 same(check(series),j.summary_hash);same(series,j.series);
 same(information(series,d.rows),j.information);
 const marked=series.filter(v=>v.alignment!==null),common=marked.filter(v=>v.alignment.allocation);
 same(marked.length,48);
 same([j.verified_pm,j.marked,j.matched_clocks,j.static_words,j.counts_verified],[96,48,common.length,296*q.words,96*total]);
 ok(d.samples.every(s=>s.W>0));
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,['plain','pm']);
 const m=d.samples;
 const a=m.findLastIndex(s=>s.sample_ns<=d.rows[8].include_start),h=m.findIndex(s=>s.start_ns>=d.rows.at(-1).checked_ns);
 const br=2e6*(m[h].delta_mJ-m[a].delta_mJ)/(m[h].e1_ns+m[h].e0_ns-m[a].e0_ns-m[a].e1_ns);
 for(let [, , ,u,v] of d.rechecks)ok(u.W>0&&v.W>0);
 const coverage={...monitor,active,samples:m.length,checkpoints:d.checkpoints.length,rechecks:d.rechecks.length,
        max_gap_ns:Math.max(...m.slice(1).map((s,i)=>s.start_ns-m[i].start_ns)),bracket:[a,h],bracket_W:br,power_certified:false};
 near(coverage,j.samples);
 same(j.paired,paired(d));const chk=d.samples.flatMap((s,i)=>(s.retry_bad?[0,1,1,0]:[0,1]).map(r=>[i,r]));
 same(chk,d.client_checks);same(chk.length/2,j.paired_censuses);
 pin(root+'r64/power_interval.cjs','f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
 const e=require(root+'r64/power_interval.cjs').compare(d.samples,d.rows[8].include_start,d.rows.at(-1).checked_ns);
 const gap=Math.max(...d.samples.slice(13,-1).map((x,i)=>x.e1_ns-d.samples[12+i].e0_ns));
 same(gap,j.gap_ns);near(e,j.energy);
 same(j.timing_usable,gap<=1e9&&e.consistent===true&&e.enough_coverage===true);

 return {common:common.length,series:series.length,words:j.static_words,tensor:j.counts_verified,timing:j.timing_usable};
}
function test(b,j){
 const out=assess(b,j,true);
 same([out.series,out.common,out.timing],[96,48,true]);
 ok.throws(()=>assess(b,j,false));
 const d=JSON.parse(z.gunzipSync(b));
 let n=0;
 function bad(items,k,v,exam){
   const old=items[k];items[k]=v;
   try{ok.throws(exam);n++}finally{items[k]=old}
 }
 for(let g of d.profiles){
   const name=g.tag,run=()=>decode(g,name);
   for(let [k,v] of Object.entries({tag:'wrong',ordinal:false,event_ns:-1,period:140000,reversed:1,reason:3,overflow:1,filled:50,cap:27,bytes:0}))bad(g,k,v,run);
   for(let [i,v] of [160129,1.5,true,0,-1].entries())bad(g.grid[170],i,v,run);
   bad(g.initial,2,42,run);
 }
 for(let [k,v] of Object.entries({event_ns:0,begin_ns:200,tag:'b2',markers:null,errors:1,boundaries:1,words:41,
        warps:1,mode:1,phase:'plain',index:0}))bad(d.rows[9],k,v,()=>verifyRows(d.rows));
 bad(d.catalog.pm,'digest','bad',()=>catalog(d.catalog));
 bad(d.device_capacity,'q0',0,()=>capacity(d));
 bad(d.probe_capacity.paired,2,20,()=>capacity(d));
 const g=d.profiles[0],row=d.rows[9];
 for(const [a,b] of [[80,81],[400,1],[401,2]]){
    g.grid[b][3]+=g.grid[a][3];g.grid[a][3]=0;
    const x=one(g,row);
    if(a===80)same(x.internal_empty,1);
    if(a===401)same([x.alignment.allocation,x.alignment.until],[null,null]);
 }
 console.log('Simulated input only. Rejections',n,'series digest',j.summary_hash);
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(args.length===1&&args[0]==='--plan')console.log(id);
 else if(args.length===1&&args[0]==='--pipe'){
    const [gzip,j]=JSON.parse(fs.readFileSync(0));
    test(Buffer.from(gzip,'base64'),j);
 }else if(args.length===2)console.log(assess(fs.readFileSync(args[0]),JSON.parse(fs.readFileSync(args[1]))));
 else throw Error('Expected --pipe, --plan or trace.json.gz results.json');
}
module.exports={assess,plan,one,information,decode};