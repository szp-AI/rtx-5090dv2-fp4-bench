'use strict';
// Independent audit of acquisition prerequisites, duration gate and every valid time origin.
const fs=require('node:fs'),ok=require('node:assert/strict'),z=require('node:zlib'),path=require('node:path');
const {enc,sha,r,read,OPS,WORDS,periods,stats,rate,fields,nat,required,reference,rebuild,windows,validate,instruments,same}=require('./stream107.cjs');
const locks={83:'f795e42a5006b28cf834a3cce1e5a1254449790f797ef1fbde97c32623c8c14c',
  93:'cab53d2245529c3feae06704b76772bd6f081845ead1f8a27c0ea96a0e185c9f',
  96:'ec7440475e169fc26e99922e3ac6dd3c10fdde1961783572c754bdc65119fd11',
  97:'965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb',
  101:'cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e',
  106:'eec1f5f398c7a77feb3ed2518ddc8408e5ee0a6d4892a8d066a10533bcbdb4a8'};
const screens={},spec={},series=[96,101,106],units=[1,10,60,300,900,1800];
const hash=x=>sha(enc(x)),take=b=>JSON.parse(z.gunzipSync(b));
for(const n of Object.keys(locks)){
   const base=path.join(r,'r'+n);
   ok.equal(sha(fs.readFileSync(path.join(base,'SHA256SUMS'))),locks[n]);
   screens[n]=require(path.join(base,'check'+n+'.cjs'));
   if(n!=='97'&&n!=='93')spec[n]=screens[n].plan();
}
const link93=require(path.join(r,'r93/link93.cjs'));
function identity(n,tag){
 if(n===93){
    const q=spec[83],parts=tag.split('-'),[id,t]=parts,threads=Number(t),a=q.arms[id];
    ok(parts.length===2&&q.tags.includes(id)&&!q.controls.includes(id)&&q.nt.includes(threads)&&t===String(threads));
    const grid=130560/threads,issued=grid*threads*a.width*2048;
    ok.equal(issued,2139095040);ok.equal(32768n*BigInt(issued),OPS);
    return {study:n,tag,module:id,args:[[32768]],grid,threads,reg:a.reg,width:a.width,image:a.image,
      ops:Number(OPS),words:WORDS,issued,study_plan:'4839642bbae00123d7744b3fc135a997eff16295297b401e570a86f3ff68d834'};
 }
 const q=spec[n];
 ok(q.tags.includes(tag)&&!q.controls.includes(tag));
 const id=n===106?q.keys[tag]:tag,arm=q.arms[id],args=n===106?q.args[tag]:[[32768]];
 if(n===106){
    const m=Number(tag.slice(1));ok.equal(m,args.length);
    let counter=0;
    for(const [i,[reps,resume]] of args.entries()){
       counter+=reps;ok.equal(resume,Number(i>0));ok.equal(counter,8*Math.floor(4096*(i+1)/m));
    }
 }
 ok.equal(args.reduce((s,t)=>s+t[0],0),32768);
 const issued=arm.grid*arm.nt*arm.width*2048;ok.equal(issued,2139095040);ok.equal(32768n*BigInt(issued),OPS);
 return {study:n,tag,module:id,args,grid:arm.grid,threads:arm.nt,reg:arm.reg,width:arm.width,image:arm.image,
   ops:Number(OPS),words:WORDS,issued,study_plan:hash(q)};
}
function programs(){
 const all=series.flatMap(n=>spec[n].tags.filter(t=>!spec[n].controls.includes(t)).map(t=>identity(n,t)));
 const v=spec[83],other=v.tags.filter(k=>!v.controls.includes(k)).flatMap(k=>v.nt.map(m=>identity(93,k+'-'+m)));
 const combined=[...other,...all];
 ok.equal(combined.length,38);ok.equal(new Set(combined.map(v=>v.image)).size,20);return combined;
}
function bounds(){
 let b=1n,total=0n;
 for(let i=0n;i<=49n;i++){
    total+=b;b=b*(144n-i)/(i+1n);
 }
 ok(10200n*total<2n**144n&&10200n*(total+b)>2n**144n);
 return {contrasts:102,trials:144,threshold:95,union_numerator:String(102n*total),
    denominator:String(2n**144n),fair_independent_current_assignment_required:true};
}
function assess(files,checks,fixture=false){
 const ids=Object.keys(files);
 ok(ids.length>0&&ids.every(n=>Object.hasOwn(locks,n)&&n!=='83')&&ids.includes('97')===(ids.includes('96')||ids.includes('93')));
 ok.deepEqual(Object.keys(checks).sort(),ids.toSorted());
 const ranked=[],sources={};
 for(const k of ids){
   const n=Number(k),row=checks[k],blob=files[k];
   if(n===93){
      ok(Array.isArray(blob)&&blob.length===3);
      const verdict=link93.audit([files[97],...blob],row,fixture);
      sources[k]=blob.map(b=>sha(b));
      if(!verdict.eligible)continue;
      const [id,sz]=verdict.nominee,label=id+'-'+sz,entry=row.base.screen;
      ok(entry.timing_usable&&entry.event_excess===0);
      const v=identity(93,label),blocks=entry.capacity_blocks[sz][id],view=entry.results.timing[sz];
      const terms=['wall_ns','inside_ns','event_ns'].map(t=>{
         const x=view[t].summary[id];ok.equal(x.n,48);ok(nat(x.ns)&&x.ns>0);return x.ns;
      });
      ok(nat(blocks)&&blocks*170>=v.grid&&blocks*v.threads<=1536&&blocks*v.threads*v.reg<=65536);
      ranked.push({executable:v,blocks,fixed_48_ns:terms,rank:[Math.max(...terms),terms[0],1,93,label],screen:sources[k][0]});
      continue;
   }
   screens[k].assess(blob,row,fixture);
   sources[k]=sha(blob);
   if(n===97)continue;
   const list=row.results;
   ok.equal(row.continuous_verdict,null);ok.equal(row.independent_randomness_verified,false);
   for(const label of list.candidates){
      const view=n===106?list.panels.find(v=>v.selected===label):list;
      const res=n===106?view:list.evidence[label];
      ok(res.advance===true&&row.timing_usable===true&&row.event_excess===0);
      const v=identity(n,label),blocks=row.capacity_blocks[v.module];
      const terms=['wall_ns','inside_ns','event_ns'].map(t=>{
         const x=view.plain[t][label];ok.equal(x.n,48);ok(nat(x.ns)&&x.ns>0);return x.ns;
      });
      ok(nat(blocks)&&blocks>0&&blocks*v.threads<=1536&&blocks*v.threads*v.reg<=65536);
      ranked.push({executable:v,blocks,fixed_48_ns:terms,rank:[Math.max(...terms),terms[0],v.args.length,n,label],screen:sources[k]});
   }
 }
 if(files[96]){
    const caps=take(files[97]).device_capacity;
    for(let [k,v] of Object.entries(checks[96].capacity_blocks))ok.equal(caps[k],v);
 }
 ranked.sort((a,b)=>{
   for(let k=0;k<5;k++)if(a.rank[k]!==b.rank[k])return a.rank[k]<b.rank[k]?-1:1;
   return 0;
 });
 return {ranked,sources,bounds:bounds(),selected:ranked[0]??null};
}
function limits(){
 const all=programs(),groups={},start=1800000000000,end=start+3e9-1;
 for(const n of [93,96,101,106]){
  const v=all.filter(a=>a.study===n);
  groups[n]={images:new Set(v.map(a=>a.image)).size,settings:v.map(a=>[a.tag,a.threads,a.grid,a.reg,a.args.length])};
 }
 const bands=[],jobs=t=>Math.ceil(required(t)/16)*16;
 let t=start;
 while(t<=end){
    const count=jobs(t);let a=t,b=end+1;
    while(a+1<b){const mid=Math.floor((a+b)/2);if(jobs(mid)===count)a=mid;else b=mid}
    bands.push([count,t-start,a-start]);t=b;
 }
 const obj={programs:hash(all),screens:bounds(),groups,window_seconds:1800,minimum_count:required(start),
   band_columns:['jobs','first_extra_ns','last_extra_ns'],full_interval_group_bands_ns:bands,pilot_jobs:2048,
   pilot_last_ns:Number((20480n*OPS-1n)/23117824n),projected_only:true,
   fixed_windows:Object.fromEntries(units.map(s=>[s,required(s*1e9)]))};
 ok.equal(read('limits107.json').toString(),enc(obj)+'\n');
 return sha(read('limits107.json'));
}
function policy(){
 const baseline='9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2';
 const reader='606a2d86419d0a30280678563ceb0ad2d1fb3661029abb9fca881e0907873e35';
 const sources=Object.fromEntries(['fresh107','decode107','route107','audit107','driver107','run107'].map(s=>[s+'.py',sha(read(s+'.py'))]));
 const index=JSON.parse(read('decks107.json'));
 const physical=index.decks.map(({manifest,context},i)=>{
   const raw=read(i===0?'physical107a.json':'physical107b.json');
   const shots=86080,panels=shots*510,words=shots*WORDS;
   const encoder='1b4214aca1e79f047a7e7725a399f0b9aed6df1ea831e1b24766d1bedd6a54f0';
   ok.deepEqual(JSON.parse(raw),{scope:'synthetic_cpu_only',r88:reader,reader:sources['decode107.py'],encoder,manifest,context,
     faults:499,direct:[0,31,32,1055,1056,43039,86079],shots,words,terms:128*words,groups:shots/16,
     panels,mask_count_each:panels*128*16/6,device:false});
   return sha(raw);
 });
 const body={sources,kernels:hash(programs()),previous:locks,baseline,reader,physical,decks:sha(read('decks107.json')),
    periods,timings:'late',seconds:1800,max_extra_ns:3e9,W:WORDS,OPS:Number(OPS),goal:3352,max_gap_ns:1e9,
    windows_seconds:units,minimum_wall_pilot_TOPS:'2311.7824',rank:'max of 3 totals, wall, launches, study, tag',
    min_exact:required(1800e9),min_grouped:16*Math.ceil(required(1800e9)/16),group:16,blocks_in_flight:3};
 const raw=read('policy107.json');ok.equal(raw.toString(),enc(body)+'\n');return sha(raw);
}
function verify(raw,decks,decision,key,prior,fixture=false){
 const d=take(raw),host=d.mode==='rehearsal',long=d.mode==='duration',mode=d.mode;
 ok(Object.hasOwn(periods,mode)&&!(host&&fixture));
 fields(d,'mode kind tag series negative complete pilot segment selection blocks launches'+(host?'':' samples seen final_check after_release end_ns rechecks client_checks checkpoints paired_queries'));
 const kind=host?'host':fixture?'synthetic_timing':'device';
 ok.deepEqual([d.tag,d.complete,d.negative,d.series,d.kind],['late',true,26,key,kind]);
 ok.deepEqual(d.selection,decision);ok.equal(host,decision===null);
 if(long){
    ok.equal(prior.mode,'pilot');ok.equal(prior.qualified,true);ok.equal(prior.kind,kind);
    ok.equal(prior.series,key);ok.equal(prior.selection,hash(decision));ok.equal(prior.source,d.pilot);
 }else{ok.equal(prior,null);ok.equal(d.pilot,null)}
 const v=d.segment,n=v.rows.length,t=v.end_ns-v.start_ns;
 ok.equal(d.launches,host?0:n*decision.selected.executable.args.length);
 ok.equal(d.blocks,host?0:decision.selected.blocks);
 const logs=fixture?Array.from({length:n/16},(_,i)=>Buffer.alloc(1664,i%251)):rebuild(decks,mode);
 validate(v,host,mode,logs);
 const out={kind,mode,series:key,selection:hash(decision),shots:n,words:n*WORDS,ns:t,launches:d.launches,blocks:d.blocks,
    record:v.record_hash,pilot:d.pilot,ready:false,qualified:null,duration_pass:null,all_1800s:null,source:sha(raw)};
 if(host)return out;
 const monitor=instruments(d),g=monitor.energy;
 const stages=[8,9,10,11,12,13].map(k=>stats(v.rows.map(x=>x[k]))),dt=stages[2][4];
 const ready=g.consistent===true&&g.enough_coverage===true&&monitor.max_gap_ns<=1e9;
 Object.assign(out,{ready,monitor,wall_TOPS:rate(n,t),event_TOPS:rate(n,dt),required:required(t),event_ns:dt,
    ops:String(OPS*BigInt(n)),stages});
 if(long){
   const ts=v.rows.map(x=>x[7]-v.start_ns);
   out.windows=units.map(s=>windows(ts,t,s*1e9));
   out.duration_pass=ready&&BigInt(n)*OPS>=3352000n*BigInt(t);
   out.all_1800s=ready&&out.windows.at(-1).at_goal===out.windows.at(-1).origins;
 }else out.qualified=ready&&BigInt(n)*OPS*10n>23117824n*BigInt(t);
 return out;
}
function fromB64(record){
 const raw=Buffer.from(record,'base64');ok.equal(raw.toString('base64'),record);return raw;
}
function synthetic(inp){
 ok.equal(inp.synthetic_only,true);
 const files=Object.fromEntries(Object.entries(inp.mock).map(([k,s])=>[k,k==='93'?s.map(fromB64):fromB64(s)]));
 const entry=assess(files,inp.checks,true);ok.deepEqual(entry,inp.selection);
 const key=sha('synthetic_timing_only'),p=verify(fromB64(inp.first),null,entry,key,null,true);
 same(p,inp.pilot);
 ok.throws(()=>verify(fromB64(inp.first),null,entry,key,null));
 for(let [blob,want] of inp.long){
   const v=verify(fromB64(blob),null,entry,key,p,true);same(v,want);
   ok.equal(v.duration_pass,v.shots===86096);
 }
 return inp.long.length;
}
if(require.main===module){
 const x=process.argv.slice(2),command=x.shift();
 const get=p=>fs.readFileSync(p);
 if(command==='--plans'){console.log(hash(programs()),bounds(),limits())}
 else if(command==='--decks'){ok.equal(x.length,4);console.log(reference(x.slice(0,2).map(get),x.slice(2).map(get)))}
 else if(command==='--policy'){ok.equal(x.length,0);console.log(policy(),limits())}
 else if(command==='--pipe'){ok.equal(x.length,0);console.log('Synthetic only, durations',synthetic(JSON.parse(get(0))))}
 else{
    ok.equal(command,'--audit');ok(x.length>=3);
    const answer=JSON.parse(get(0)),decks=x.splice(0,2).map(get),raw=get(x.shift());
    const prior=answer.prior?get(x.shift()):null,files={};
    while(x.length){
       const n=x.shift();ok(Object.hasOwn(locks,n)&&!Object.hasOwn(files,n));files[n]=n==='93'?Array.from({length:3},()=>get(x.shift())):get(x.shift());
    }
    const decision=Object.keys(files).length?assess(files,answer.checks):null;
    const key=policy(),first=prior?verify(prior,decks,decision,key,null):null;
    same(first,answer.prior);
    const v=verify(raw,decks,decision,key,first);same(v,answer.report);console.log(v.mode,v.shots,v.ns,v.duration_pass);
 }
}
module.exports={programs,identity,bounds,assess,policy,verify,synthetic};
