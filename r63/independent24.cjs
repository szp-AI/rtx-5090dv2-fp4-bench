'use strict';
// Independent integer comparison and explicit proof of output ownership.
const path=require('node:path'),fs=require('node:fs'),z=require('node:zlib'),crypto=require('node:crypto');
const assert=require('node:assert/strict');
const loc=__dirname,base=path.basename(loc)==='r63'?path.dirname(loc):path.join(loc,'../release');
const file=n=>fs.readFileSync(path.join(loc,n));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const core=path.join(base,'r61');
const lock=fs.readFileSync(path.join(core,'SHA256SUMS'));
assert.equal(sha(lock),'1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542');
for(const ln of lock.toString().trim().split(/\r?\n/)){
 const [h,name]=ln.split('  ');
 assert.equal(path.basename(name),name);assert.equal(sha(fs.readFileSync(path.join(core,name))),h);
}
const {auditMeter}=require(path.join(core,'independent.cjs'));
const raw=file('targets24.json'),plan=JSON.parse(raw),ids=plan.inputs.seeds;
assert.equal(sha(raw),'31d897df10d51d44575144ae09bc6f0e20344371381ab2e694f257fc07dfad88');
assert.equal(new Set(ids).size,11);assert.equal(new Set(plan.inputs.samples.map(t=>t.output_sha256)).size,11);
assert(!plan.device_run&&!plan.inputs.device_run);
for(const key of ['binaries.json','extended.json','carry.json'])assert.equal(sha(file(key)),plan.files[key]);
const compiled=[...JSON.parse(file('binaries.json')),...JSON.parse(file('extended.json'))],names=Object.keys(plan.arms).sort();
assert.equal(compiled.length,129);assert.equal(new Set(compiled.map(v=>v.cubin_sha256)).size,129);
assert.equal(new Set(compiled.slice(1).map(v=>v.body)).size,56);
assert.equal(names.length,13);
const cert=JSON.parse(file('carry.json')),kept=[];
for(const img of compiled){
 assert(!img.loads&&!img.stores&&!img.stack&&!img.local&&!img.loads_main);
 if(img.case[0]==='q0')continue;
 const [w,tile,style,u,opt='-O3']=img.case;
 assert.equal(img.loops.length,1);
 const m=img.loops[0];assert.equal(m.mma,24*u);
 if(w!==8||style!=='cols'||u<8||opt==='-O2')continue;
 const name='x'+tile+u+opt.slice(-2);
 const g=plan.arms[name],c=cert[name];
 assert.equal(g.image,img.cubin_sha256);assert.equal(g.grid*g.nt,1360*32);
 assert.equal(g.nt,256);assert.equal(g.blocks,1);assert.equal(g.reg,img.registers);
 assert.deepEqual(g.case,img.case);assert.equal(g.ptx,img.ptx_sha256);assert.equal(g.source,img.unit_sha256);
 assert.equal(c.chains,24);assert.equal(c.locations,96);assert.equal(c.matrix,m.mma);
 assert.deepEqual(c.reuse,img.reuse);assert.equal(c.pairs_per_sm,192);
 assert.equal(Object.values(c.slots).reduce((v,n)=>v+n,0),m.mma);
 assert.equal(Object.keys(c.slots).reduce((v,k)=>v+c.slots[k]*Number(k),0),24*m.count);
 kept.push(name);
}
assert.deepEqual(kept.concat('q0').sort(),names);
assert.equal(plan.arms.q0.image,JSON.parse(fs.readFileSync(path.join(core,'host.json'))).arms.q0.image);
const owners=new Uint8Array(4177920);
for(const [h,w] of [[2,4],[4,2]]){
  owners.fill(0);
  for(let idx=0;idx<owners.length;idx++){
    const p=Math.floor(idx/8192),group=Math.floor(p/3),tile=p%3,r=(idx>>6)&127,c=idx&63;
    const a=r>>4,b=c>>3,lane=(r&7)*4+((c>>1)&3);
    const warp=tile===2?Math.floor(a/h)*(8/w)+Math.floor(b/w):4*tile+(a>>2)*2+(b>>2);
    const fragment=tile===2?16+(a%h)*w+b%w:4*(a&3)+(b&3),word=2*((r>>3)&1)+(c&1);
    const who=(((group*8+warp)*32+lane)*24+fragment)*4+word;
    assert(who>=0&&who<owners.length&&!owners[who]);owners[who]=1;
  }
  assert(owners.every(k=>k===1));
}
assert.equal(1360*24*65536*32768,70093866270720);
const schedule=[];
for(const k of names)schedule.push(['layout',0,0,k,1]);
for(const k of names.slice().reverse())schedule.push(['warm',1,0,k,1]);
for(const i of [1,2]){
 const order=names.slice().sort((a,b)=>sha(ids[i]+'|'+a)<sha(ids[i]+'|'+b)?-1:1);
 for(const d of [0,1])for(const k of (d?order.slice().reverse():order))schedule.push(['screen',i,d,k,4]);
}
const remaining=Array.from({length:8},(_,i)=>i+3).sort((a,b)=>sha(ids[a])<sha(ids[b])?-1:1);
const seats=new Set();
for(const [i,n] of remaining.entries()){
 for(const side of [i%2,1-i%2]){
   const all=new Set(),bits=[];
   for(let j=-2;j<8;j++){
      const b='00010111'[(8+i+(side?7-j:j))%8];
      bits.push(b);
      schedule.push([j<0?'prime':'holdout',n,side,b==='1'?'pick':'q0',4]);
      if(j>=0){
        const k=bits.slice(-3).join('');
        all.add(k);seats.add(side+':'+j+':'+k);
      }
   }
   assert.equal(all.size,8);
 }
}
assert.equal(seats.size,128);assert.deepEqual(schedule,plan.schedule);
const OPS=70093866270720n;
function speed(rows,key,pick){
 const a=rows.filter(x=>x.tag===pick),q=rows.filter(x=>x.tag==='q0');
 assert(a.length&&a.length===q.length&&a.length+q.length===rows.length);
 const sum=xs=>xs.reduce((z,r)=>z+BigInt(r[key]),0n);
 const u=sum(a),v=sum(q),work=4n*BigInt(a.length)*OPS;
 const tops=t=>Number(work)/Number(t*1000n);
 return {n:a.length,candidate:tops(u),baseline:tops(v),ratio:Number(v)/Number(u),
   gain:v*25000n>u*25561n,absolute:work>2311780n*u,fine:10n*work>23117824n*u,target:work>=3352000n*u};
}
const keys=['phase','index','side','tag','count','words','errors','boundaries','include_start','begin_ns','end_ns','checked_ns','event_ns','wall_ns'];
const integers=keys.filter(k=>!['phase','tag','boundaries'].includes(k));
function review(doc){
 assert.deepEqual(Object.keys(doc).sort(),'input_contract code complete rows samples checkpoints rechecks seen final_check after_release device_capacity pick end_ns'.split(' ').sort());
 assert.equal(doc.input_contract,sha(raw));assert.equal(doc.complete,true);
 assert.deepEqual(Object.keys(doc.code).sort(),['audit24.py','chains.py','plan24.py','trial24.py','wide.py']);
 for(const [k,value] of Object.entries(doc.code))assert.equal(sha(file(k)),value);
 const rows=doc.rows;
 assert.equal(rows.length,238);assert.deepEqual(Object.keys(doc.device_capacity).sort(),names);
 const capacity={};
 for(const k of names){
    const n=doc.device_capacity[k];assert(Number.isSafeInteger(n)&&n>0);
    capacity[k]=n*plan.arms[k].nt/32;assert(capacity[k]<=48);
 }
 let last=0,words=0,launches=0,scored=0,timers=true,total=0,events=0,excess=[];
 for(const [i,r] of rows.entries()){
   assert.deepEqual(Object.keys(r).sort(),keys.slice().sort());
   assert(integers.every(k=>Number.isSafeInteger(r[k])&&r[k]>=0));
   assert.deepEqual(keys.slice(0,5).map(k=>r[k]),schedule[i].map(k=>k==='pick'?doc.pick:k));
   assert(r.words===r.count*4177920&&r.errors===0&&r.boundaries===true);
   assert(last<=r.include_start&&r.include_start<1e11&&r.include_start<=r.begin_ns&&r.begin_ns<r.end_ns&&r.end_ns<r.checked_ns);
   assert(r.event_ns>0&&r.event_ns<1.2e9&&r.wall_ns===r.end_ns-r.begin_ns&&r.wall_ns<1.4e9);
   last=r.checked_ns;
   excess.push(r.event_ns-r.wall_ns);
   if(999n*BigInt(r.event_ns)>1000n*BigInt(r.wall_ns)+2000000n)timers=false;
   words+=r.words;launches+=r.count;total+=r.wall_ns;events+=r.event_ns;
   if(r.phase==='holdout')scored+=r.count;
 }
 const rank=names.filter(k=>k!=='q0').map(k=>{
   const both=[0,1].map(j=>rows.filter(r=>r.phase==='screen'&&r.side===j&&r.tag===k).reduce((z,r)=>z+r.wall_ns,0));
   return [Math.max(...both),both[0]+both[1],k];
 }).sort((a,b)=>a[0]-b[0]||a[1]-b[1]||(a[2]<b[2]?-1:1));
 const pick=rank[0][2];
 assert.equal(pick,doc.pick);
 const {active,monitor}=auditMeter(doc,['screen','holdout']);
 const m=doc.samples;
 const stop=m.findIndex(q=>q.e0_ns>=last);
 assert(stop>12&&m[12].e1_ns<=rows[0].include_start);
 let upper=0,lower=0;
 for(let i=13;i<=stop;i++){
   upper=Math.max(upper,m[i].e1_ns-m[i-1].e0_ns);
   lower=Math.max(lower,m[i].e0_ns-m[i-1].e1_ns);
 }
 const coverage={...monitor,active,max_energy_gap_lo_ns:lower,max_energy_gap_hi_ns:upper,energy_bracket:[12,stop],
   actual_spacing_ok:upper<=1e9,timers_ok:timers,event_sum_ns:events,wall_sum_ns:total,
   excess_count:excess.filter(v=>v>0).length,max_event_excess_ns:Math.max(...excess),
   samples:m.length,checkpoints:doc.checkpoints.length,rechecks:doc.rechecks.length};
 const eligible=timers&&upper<=1e9;
 const holdout=rows.filter(x=>x.phase==='holdout'),aggregate={},score={},subsets={};
 let signal=false,all=true;
 for(const key of ['event_ns','wall_ns']){
   const rate=l=>speed(l,key,pick);
   aggregate[key]=rate(holdout);score[key]=[];subsets[key]=[];
   for(const side of [0,1]){
     const subset=holdout.filter(q=>q.side===side),byPosition=Array.from({length:8},()=>[]),pairs={'00':[],'01':[],'10':[],'11':[]};
     for(const [i,r] of rows.entries()){
       if(r.phase!=='holdout'||r.side!==side)continue;
       const lab=j=>rows[j].tag===pick?'1':'0';
       pairs[lab(i-2)+lab(i-1)].push(r);byPosition[i%10].push(r);
     }
     const z=rate(subset);
     signal ||= z.absolute||z.gain;all &&= z.target;score[key].push(z);
     subsets[key].push({history:Object.fromEntries(Object.entries(pairs).map(([k,v])=>[k,rate(v)])),position:byPosition.map(rate)});
   }
 }
 return {eligible,signal:eligible?signal:null,all_four:eligible?all:null,qualification:null,pick,coverage,score,aggregate,subsets,capacity,words,launches,scored_launches:scored};
}
function same(guess,py){
 for(const [k,x] of Object.entries(guess)){
    if(x&&typeof x==='object')same(x,py[k]);
    else if(typeof x==='number'&&!Number.isInteger(x))assert(Math.abs(x-py[k])<1e-9,k);
    else assert.equal(x,py[k],k);
 }
}
if(process.argv.length===2){
 console.log('Plan only. Checked',owners.length,'addresses and',seats.size,'position/history cells.');
}else if(process.argv[2]==='--test'){
 let n=0,m=0;
 for(const line of fs.readFileSync(0,'utf8').trim().split(/\r?\n/)){
   const [doc,result]=JSON.parse(line);same(review(doc),result);n++;
   if(n!==1)continue;
   for(const row of doc.rows){
     row.words--;assert.throws(()=>review(doc));row.words++;m++;
   }
   for(const point of doc.checkpoints){
     const save=point[1];point[1]=-9;assert.throws(()=>review(doc));point[1]=save;m++;
   }
 }
 assert.equal(n,7);assert.equal(m,729);console.log('Synthetic time cases',n,'rejections',m);
}else{
 const parsed=JSON.parse(z.gunzipSync(fs.readFileSync(process.argv[2]))),record=review(parsed);
 if(process.argv[3])same(record,JSON.parse(fs.readFileSync(process.argv[3],'utf8')));
 console.log(JSON.stringify({pick:record.pick,eligible:record.eligible,signal:record.signal,aggregate:record.aggregate,words:record.words}));
}
