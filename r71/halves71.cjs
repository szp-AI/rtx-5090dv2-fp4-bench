'use strict';
// Revisit the matched pairs in the previous trial, then repeat on the middle captures.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),a=require('node:assert/strict');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const names={E:'sm__cycles_elapsed',A:'sm__cycles_active',T:'sm__inst_executed_pipe_tensor',R:'smsp__warps_eligible',
 M:'smsp__warps_issue_stalled_math_pipe_throttle',S:'smsp__warps_issue_stalled_short_scoreboard',
 W:'smsp__warps_active',I:'sm__issue_active',P:'sm__pipe_tensor_cycles_active',B:'smsp__warps_issue_stalled_barrier'};
const map=new Map(Object.entries(names).map(([key,v])=>[v+'.sum',key]));
const ns=['event_ns','wall_ns'];
const sum=r=>r.reduce((a,b)=>a+b,0);
const median=r=>{let q=r.slice().sort((a,b)=>a-b),j=q.length>>1;return(q[j]+q[q.length-j-1])/2;};
function matched(doc,next){
 const n=next?48:16;
 a.equal(doc.complete,true);a.equal(doc.groups.length,36);a.equal(doc.rows.length,12+36*n);
 let plain=[],profile=[];
 for(const [j,g] of doc.groups.entries()){
   const mode=g?g.metrics.map(k=>{a(map.has(k));return map.get(k)}).join(''):'off';
   const labels=new Map(g?.raw.map(v=>[v.name,v.counters])||[]);
   if(g){a.equal(labels.size,16);a.equal(g.dropped,0);a.equal(g.manual,true);a.equal(g.passes,1);}
   for(let offset=0;offset<n;offset+=16){
     const begin=12+j*n+offset,rows=doc.rows.slice(begin,begin+16);
     const measured=!!g&&(!next||offset===16);
     if(measured)a.deepEqual(g.event_ns,rows.map(q=>q.event_ns));
     const parts=new Map;
     for(let [slot,r] of rows.entries()){
       a.equal(r.slot,slot);a.equal(r.errors,0);a.equal(r.words,4177920);a(r.boundaries);
       a.equal(r.phase,measured?'profiled':'plain');a.equal(r.wall_ns,r.end_ns-r.begin_ns);
       let x={...r};
       if(measured){
         const name='x'+String(slot).padStart(2,'0')+'_'+r.tag+'_'+r.index+'_'+slot;
         a.equal(g.planned[slot],name);
         const c=labels.get(name);a.equal(c.length,mode.length);
         for(const [i,k] of [...mode].entries())x[k]=c[i];
         if('T' in x)a.equal(x.T,2139095040);
       }
       if(!parts.has(r.tag))parts.set(r.tag,[]);parts.get(r.tag).push(x);
     }
     a.equal(parts.size,4);
     for(let v of parts.values()){
       a.equal(new Set(v.map(r=>r.index)).size,1);a.equal(v.length,4);
       (measured?profile:plain).push({v,mode:measured?mode:'off'});
     }
   }
 }
 a.equal(plain.length,next?312:24);a.equal(profile.length,120);return {plain,profile};
}
function halves(groups,by,mode){
 const keys=ns.concat(mode==='off'?[]:[...mode]);
 const pool=[[],[]],parts=[];
 function agg(rr){
   const b=Object.fromEntries(keys.map(k=>[k,sum(rr.map(y=>y[k]))]));
   const x={ns:b[by]};
   if('E' in b)x.E_time=b.E*1000/(170*b[by]);
   if('T' in b){
     x.T_A=b.T/b.A;x.A_E=b.A/b.E;x.T_E=b.T/b.E;
     for(const k of [...mode.slice(3)]){x[k+'_T']=b[k]/b.T;x[k+'_A']=b[k]/b.A;}
     if('W' in b)x.R_W=b.R/b.W;
     a(Math.abs(x.T_A*x.A_E*x.E_time/(b.T*1000/(170*b[by]))-1)<1e-12);
   }
   return x;
 }
 let ties=0,disagree=0;
 for(let {v} of groups){
    let r=v.slice().sort((a,b)=>a[by]-b[by]||a.slot-b.slot);
    ties+=Number(r[1][by]===r[2][by]);
    const k=by===ns[0]?ns[1]:ns[0];
    disagree+=Number(Math.max(r[0][k],r[1][k])>Math.min(r[2][k],r[3][k]));
    let v0=r.slice(0,2),v1=r.slice(2);pool[0].push(...v0);pool[1].push(...v1);parts.push([agg(v0),agg(v1)]);
 }
 const [fast,slow]=pool.map(agg);let statistics={};
 for(let k of Object.keys(fast)){
    const pairs=parts.map(v=>v.map(x=>x[k]));
    const ratios=pairs.filter(([f])=>f!==0).map(([f,s])=>s/f-1);
    statistics[k]={greater:pairs.filter(([f,s])=>s>f).length,less:pairs.filter(([f,s])=>s<f).length,
      equal:pairs.filter(([f,s])=>s===f).length,relative_count:ratios.length,
      median_relative:ratios.length?median(ratios):null,pooled_relative:fast[k]?slow[k]/fast[k]-1:null,
      fast:fast[k],slow:slow[k]};
 }
 return {n:groups.length,ties,other_clock_inversion:disagree,statistics};
}

function assess(file,next){
 const raw=fs.readFileSync(file),doc=JSON.parse(z.gunzipSync(raw)),hash=sha(raw);
 if(!next)a.equal(hash,'5097b6a87f9207c34cb76446c5610d157c88c1980c410434d5cdefd69fe5163c');
 const {plain,profile}=matched(doc,next),out={sha256:hash};
 for(let endpoint of ns){
   const common=profile.filter(g=>g.mode.includes('T'));
   a.equal(common.length,next?96:120);
   const result={plain:halves(plain,endpoint,'off'),profiled:halves(profile,endpoint,'E'),
        tensor:halves(common,endpoint,next?'EAT':'EATR')};
   for(let mode of new Set(profile.map(g=>g.mode))){
     const group=profile.filter(g=>g.mode===mode);a.equal(group.length,24);
     result[mode]=halves(group,endpoint,mode);
   }
   out[endpoint]=result;
 }
 return out;
}
const prior=path.join(__dirname,fs.existsSync(path.join(__dirname,'../r65'))?'../r65':'../release/r65','capture.json.gz');
const before=assess(prior,false);
if(process.argv[2]==='--prior'){
 console.log(JSON.stringify(before));process.exit();
}
const report={r65:before,r71:assess(process.argv[3]||path.join(__dirname,'capture71.json.gz'),true)};
if(process.argv[2]==='--make'){
 console.log(JSON.stringify(report));process.exit();
}
a.deepEqual(JSON.parse(fs.readFileSync(path.join(__dirname,'halves71.json'))),report);
const d=JSON.parse(fs.readFileSync(path.join(__dirname,'analysis71.json')));
for(const [source,key] of [['plain','plain'],['profiled','profiled'],['tensor','common_T']]){
 const x=report.r71.event_ns[source],y=d.results[key];a.equal(x.n,y.cells);a.equal(x.ties,y.cutoff_ties);
 a.equal(x.statistics.ns.median_relative,y.median_gap);
 if(source==='tensor')a.equal(x.statistics.T_A.greater,y.slow_higher.T_A);
}
console.log('R65 and R71, matched group counts',before.event_ns.tensor.n,report.r71.event_ns.tensor.n);
