'use strict';
// Diagnostic stratification only. Do not select another winner or change the clock.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const z=require('node:zlib'),ok=require('node:assert/strict');
const sum=(a,f)=>a.reduce((s,q)=>s+f(q),0);
function band(ns){
 const a=ns.slice().sort((p,q)=>p-q),n=a.length;
 if(!n)return null;
 return [n,a[0],a[(n-1)>>1]+a[n>>1],a[n-1],sum(a,x=>x)];
}
function run(folder){
 const raw=fs.readFileSync(path.join(folder,'capture67.json.gz'));
 const d=JSON.parse(z.gunzipSync(raw));
 ok.equal(d.complete,true);ok.equal(d.rows.length,200);
 const cutoff=127000000,labels=['q0','single','grid','loop'];
 const rows=d.rows.map((x,i)=>{
   const a=d.checkpoints[13+2*i][1],b=d.checkpoints[14+2*i][1];
   const sample=[a,b].filter(v=>v!==-1).map(v=>d.samples[v]);
   ok(sample.every(s=>s.start_ns>=x.include_start&&s.sample_ns<=x.checked_ns&&
       (s.sample_ns<=x.begin_ns||s.start_ns>=x.end_ns)));
   return {...x,pre:Number(a>=0),post:Number(b>=0),poll:sample.length,cap:sample.filter(v=>v.flags&4).length,
       elapsed:sum(sample,v=>v.sample_ns-v.start_ns),retry:sample.filter(v=>v.retry_bad).length};
 });
 const observations=rows.slice(8).map((x,i)=>({...x,previous:rows[7+i],idle:x.begin_ns-rows[7+i].end_ns}));
 const slow=x=>Number(x.wall_ns>cutoff),hit=x=>Number(x.event_ns>cutoff);
 const population=g=>({
    n:g.length,pre:sum(g,x=>x.pre),post:sum(g,x=>x.post),reads:sum(g,x=>x.poll),
    cap:sum(g,x=>x.cap),poll_ns:sum(g,x=>x.elapsed),retry:sum(g,x=>x.retry),
    long_wall:sum(g,slow),long_event:sum(g,hit),disagree:sum(g,x=>Number(slow(x)!==hit(x))),
    wall:band(g.map(x=>x.wall_ns)),event:band(g.map(x=>x.event_ns)),idle:band(g.map(x=>x.idle)),
    forward:sum(g,x=>Number(!x.side)),preceded_poll:sum(g,x=>Number(x.previous.poll>0)),
    preceding_cap:sum(g,x=>x.previous.cap),input:[2,3,4,5,6,7].map(i=>g.filter(x=>x.index===i).length)
 });
 const arms={},strata={};
 for(const label of labels){
    const subset=observations.filter(x=>x.tag===label);ok.equal(subset.length,48);
    arms[label]=population(subset);
    strata[label]=[subset.filter(x=>!x.previous.poll),subset.filter(x=>x.previous.poll&&!x.previous.cap),
       subset.filter(x=>x.previous.poll&&x.previous.cap)].map(population);
 }
 const parts=[[],[]],differences=[[],[]];
 for(let i=0;i<observations.length;i+=4){
    const cells=observations.slice(i,i+4);
    ok.equal(new Set(cells.map(x=>x.tag)).size,4);ok.equal(new Set(cells.map(x=>x.index)).size,1);
    const x=cells.find(q=>q.tag==='grid'),y=cells.find(q=>q.tag==='single');
    parts[slow(x)].push(x);
    differences[slow(x)].push([x.wall_ns-y.wall_ns,x.event_ns-y.event_ns]);
 }
 const contrasts=parts.map((items,k)=>({grid:population(items),
    paired_wall:band(differences[k].map(p=>p[0])),paired_event:band(differences[k].map(p=>p[1]))}));
 const clocks=['wall_ns','event_ns'];
 const out={sha256:crypto.createHash('sha256').update(raw).digest('hex'),post_hoc:true,
    affects_decision:false,threshold_ns:cutoff,arms,preceding_strata:strata,contrasts,
    grid_reduction_ns:clocks.map(t=>sum(parts[1],x=>x[t])-parts[1].length*Math.ceil(sum(parts[0],x=>x[t])/parts[0].length)),
    max_other:clocks.map(t=>Math.max(...observations.filter(x=>x.tag!=='grid').map(x=>x[t]))),
    power_bits:observations.filter(r=>r.cap>0).length,observed_retry_indices:d.rechecks.map(q=>q[0])};
 return out;
}
if(require.main===module){
 const folder=process.argv[2]||__dirname,doc=run(folder);
 if(process.argv[3]==='--emit')console.log(JSON.stringify(doc));
 else{
    ok.deepEqual(doc,JSON.parse(fs.readFileSync(path.join(folder,'split67.json'))));
    console.log('Grid',doc.arms.grid.long_wall,'of',doc.arms.grid.n,'above the post hoc threshold on the wall clock.');
 }
}
module.exports={run};
