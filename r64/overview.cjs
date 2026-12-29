'use strict';
// All inputs are anonymous. No clock outside the recorded run is used.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const z=require('node:zlib'),h=require('node:crypto');
const folder=fs.existsSync(path.resolve(__dirname,'../r61'))?path.resolve(__dirname,'..'):path.resolve(__dirname,'../release');
const raw=(...p)=>fs.readFileSync(path.join(...p));
const read=(...p)=>JSON.parse(raw(...p));
const hash=b=>h.createHash('sha256').update(b).digest('hex');
const constants=[['measured','r61','host','holdout',100,340],['paired','r61','host','paired',82,322],
                 ['panel12','r62','targets','holdout',238,874],['panel24','r63','targets24','holdout',238,874]];
const write=Object.fromEntries;
const ops=2n*510n*128n*64n*128n*65536n;
const words=510*128*64;
const ns=n=>Number(ops*BigInt(n)/3352000n);
const rate=(n,t)=>Number(ops*BigInt(n))/(1000*t);
const add=v=>v.reduce((s,t)=>s+t,0);
const median=v=>{const a=[...v].sort((x,y)=>x-y);return (a[(a.length-1)>>1]+a[a.length>>1])/2};
const family=r=>r.tag==='q0'||r.tag==='q0_repeat'?'q0':r.tag;
function capacity(a,blocks){
 assert(Number.isSafeInteger(blocks)&&blocks>0);
 assert(Number.isSafeInteger(a.reg)&&a.reg>0&&a.reg<=255&&Number.isSafeInteger(a.nt)&&a.nt%32===0&&a.nt>=32);
 assert(32>=blocks&&blocks*a.nt<=1536&&blocks*a.nt*a.reg<=65536);
 return {reported_blocks:blocks,threads:a.nt,registers:a.reg,registers_per_sm:blocks*a.nt*a.reg,
         upper:Math.floor(Math.min(1536/a.nt,65536/(a.nt*a.reg))),warps:blocks*a.nt/32};
}
function result(name,arms,m,phase,number,count){
 const d=JSON.parse(z.gunzipSync(m));
 const pick=d.pick||d.winner;
 const pair=name==='paired',initial=name==='measured';
 assert.equal(d.complete,true);assert.equal(d.rows.length,number);assert.equal(add(d.rows.map(r=>r.count)),count);
 const keys=pair?['q0',pick]:Object.keys(arms);
 assert.deepEqual(Object.keys(d.device_capacity).sort(),keys.sort());
 const caps=write(keys.map(k=>[k,capacity(arms[k],d.device_capacity[k])]));
 const invalid=add(keys.map(k=>Math.trunc(1536/arms[k].nt)-caps[k].upper));
 let prev=0;
 for(const r of d.rows){
   assert.equal(r.words,words*r.count);assert.equal(r.errors,0);assert.equal(r.boundaries,true);
   assert(prev<r.include_start&&r.include_start<r.begin_ns&&r.begin_ns<r.end_ns&&r.end_ns<r.checked_ns);
   assert.equal(r.wall_ns,r.end_ns-r.begin_ns);assert(r.event_ns>0);
   assert(r.count===1||r.count===4);assert.equal(r.index===0,r.phase==='layout');
   prev=r.checked_ns;
 }
 const all=d.rows.filter(r=>r.index>0);
 const scored=all.filter(r=>r.phase===phase&&(!initial||r.tag!=='q0_repeat'));
 function totals(seq){
   const n=add(seq.map(r=>r.count)),wall=add(seq.map(r=>r.wall_ns)),event=add(seq.map(r=>r.event_ns));
   const internal=add(seq.map(r=>r.checked_ns-r.include_start));
   assert(n>0&&wall>0&&event>0&&internal>=wall);
   return {launches:n,wall_ns:wall,event_ns:event,checked_ns:internal,wall_TOPS:rate(n,wall),
      event_TOPS:rate(n,event),checked_TOPS:rate(n,internal),target_ns:ns(n),within_wall:wall<=ns(n)};
 }
 function compare(rows){
   const q=totals(rows.filter(r=>family(r)==='q0')),v=totals(rows.filter(r=>family(r)===pick));
   assert.equal(q.launches,v.launches);
   return {base:q,candidate:v,wall_ratio:q.wall_ns/v.wall_ns,event_ratio:q.event_ns/v.event_ns};
 }
 const combined=compare(scored),inputs=[...new Set(scored.map(r=>r.index))].sort((x,y)=>x-y);
 const sides=[0,1].map(s=>compare(scored.filter(r=>r.side===s)).wall_ratio);
 const per=inputs.map(i=>compare(scored.filter(r=>r.index===i)).wall_ratio);
 const q=d.samples;
 const peak=clock=>Math.max(...all.map(r=>rate(r.count,r[clock])));
 assert.equal(q.every(z=>z.limit===400&&z.enforced===400&&z.C<63&&(z.flags&232)===0),true);
 return {name,pick,sha256:hash(m),caps,impossible_in_thread_only_check:invalid,combined,
   input_count:per.length,better_inputs:per.filter(x=>x>1).length,median_ratio:median(per),by_side:sides,
   max_C:Math.max(...q.map(r=>r.C),...d.rechecks.flatMap(r=>[r[3].C,r[4].C])),
   rows:d.rows.length,non_layout_batches:all.length,launches:count,full_launches:add(all.map(r=>r.count)),
   words:count*words,peak_wall:peak('wall_ns'),peak_event:peak('event_ns'),
   target_batches:all.filter(r=>r.wall_ns<=ns(r.count)).length};
}
function build(){
 const trials=constants.map(([name,r,f,phase,n,count])=>result(name,read(folder,r,f+'.json').arms,
             raw(__dirname,name+'.json.gz'),phase,n,count));
 const total=k=>add(trials.map(x=>x[k]));
 const peaks=k=>Math.max(...trials.map(x=>x[k]));
 const peak_wall=peaks('peak_wall');
 const out={trials,batches:total('rows'),launches:total('launches'),full_launches:total('full_launches'),
    words:total('words'),target_batches:total('target_batches'),full_batches:total('non_layout_batches'),
    peak_wall,peak_event:peaks('peak_event'),max_C:peaks('max_C'),launch_budget_ns:ns(1),
    gap_even_fastest:3352/peak_wall-1,continuous_verdict:null};
 assert.deepEqual([out.batches,out.launches,out.full_launches,out.words],[658,2410,2372,10068787200]);
 assert.deepEqual(trials.map(v=>v.impossible_in_thread_only_check),[9,9,65,69]);
 return out;
}
module.exports={build,capacity};
if(require.main===module){
 const x=build();
 if(process.argv[2]!=='--compute')assert.deepEqual(x,read(__dirname,'overview.json'));
 console.log(JSON.stringify(x));
}
