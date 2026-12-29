'use strict';
// Independent interval merge, integer bisection, and forward sensor replay.
// Optional arguments point to local numeric data only.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),assert=require('node:assert/strict');
const file=f=>fs.readFileSync(f);
const load=n=>JSON.parse(file(path.join(__dirname,n+'.json')));
const policy=load('prl_headroom').fixed,anchor=load('production_days').plan.fixed;
const MS=86400000,goal=400000000000n;
const good=x=>Number.isSafeInteger(x)&&x>=0;
function merge(times,extent,width=MS){
 const starts=[0,...times.map(x=>x*1000)];
 let right=0,total=0;
 for(const start of starts){
    const edge=Math.min(width,start+extent);
    total+=Math.max(0,edge-Math.max(right,start));right=Math.max(right,edge)
 }
 return total
}
function summarize(amount){
 const [s,a,b,c,err,close,missing,extra]=policy.day;
 assert(s===86400&&err>=close);
 const extraMs=policy.ok_ms+policy.other_ms+(missing+extra+policy.restart_credit_s)*1000;
 const work=(BigInt(a+b+c)<<53n)+BigInt(extraMs)*goal;
 const rate=t=>Number(work+goal*BigInt(amount(t)))/86400000000000000;
 let left=-1,right=32001;
 while(left+1<right){
    const mid=(left+right)>>1;
    if(work+goal*BigInt(amount(mid))>=goal*BigInt(MS))right=mid;
    else left=mid
 }
 const points=[12240,13240,14240];
 return {minimum_ms:right===32001?null:right,rate0:rate(0),at_12240:points.map(rate),
    seconds_12240:points.map(x=>amount(x)/1000)}
}
function sensor(meta,fileName,epoch,times,index){
 const raw=file(meta).toString(),d=JSON.parse(raw);
 assert.equal(d.step_ns,[1000000000,999713000][index]);
 const origin=BigInt(raw.match(/"utc_origin_ns"\s*:\s*(\d+)/)[1])-BigInt(epoch)*1000000000n;
 const points=new Map();
 const lines=file(fileName).toString('ascii').split(/\r?\n/);lines.pop();
 assert.equal(lines.shift(),'index,enter_ns,energy_ns,exit_ns,delta_mJ,limit_mW,enforced_mW,avg_mW,instant_mW,usage_mW,C,util,sm_mhz,mem_mhz,flags,wall_delta_ns');
 for(const [j,line] of lines.entries()){
    const row=line.split(',').map(Number);assert.equal(row.length,16);assert(row.every(good));
    const mark=Number((origin+BigInt(row[15]))/1000000000n);
    points.set(mark,points.has(mark)?null:{row,j})
 }
 const init=()=>({jobs:0,readings:0,total_pct:0,high:0,any_high:0,all_high:0,zero:0});
 const before=init(),after=init();
 function add(q,a){
    q.jobs++;q.readings+=6;
    q.any_high+=Number(Math.max(...a)>=90);q.all_high+=Number(Math.min(...a)>=90);
    for(const x of a){q.total_pct+=x;q.high+=Number(x>=90);q.zero+=Number(!x)}
 }
 let isolated=0;
 for(const [k,e] of times.entries()){
    const t=e.stamp;
    if(t-12<e.lower||t+12>e.upper||k>0&&times[k-1].stamp>=t-12||
       k<times.length-1&&times[k+1].stamp<=t+12)continue;
    isolated++;
    const util=[];
    let prev=null;
    for(let clk=t-10;clk<t+10;clk++){
       const here=points.get(clk);if(!here)break;
       const r=here.row;
       if(r[5]!==400000||r[6]!==400000)break;
       if(prev){
          const step=r[3]-prev.row[3];
          if(prev.j+1!==here.j||r[0]!==prev.row[0]+1||Math.abs(step-d.step_ns)>50000000||
             Math.abs(r[15]-prev.row[15]-step)>50000000)break
       }
       util.push(r[11]);prev=here;
    }
    if(util.length!==20)continue;
    add(before,util.slice(0,6));add(after,util.slice(14));
 }
 return {announcements:times.length,isolated,before,after}
}
function trace([logs,powerA,metaA,powerB,metaB,epoch]){
 const day=JSON.parse(z.gunzipSync(file(logs))),times=[];
 for(const s of day.parts)for(const stamp of s.jobs){
    if(stamp>anchor&&stamp<=anchor+86400)
       times.push({stamp,lower:Math.max(anchor,s.first),upper:Math.min(anchor+86400,s.last)})
 }
 assert.equal(times.length,policy.job_count);
 assert(times.every((x,k)=>!k||x.stamp>=times[k-1].stamp));
 const local=times.map(x=>x.stamp-anchor),union=t=>merge(local,t);
 const curve=Array.from({length:32},(_,i)=>(union(i*1000+1000)-union(i*1000))/1000);
 const meters=[sensor(metaA,powerA,epoch,times,0),sensor(metaB,powerB,epoch,times,1)];
 return {curve,meters,analysis:summarize(union)}
}
function equivalent(a,b){
 for(const k of ['minimum_ms','seconds_12240'])assert.deepEqual(a[k],b[k]);
 for(const [k,f] of [a.rate0,...a.at_12240].entries())assert(Math.abs(f-[b.rate0,...b.at_12240][k])<1e-9)
}
if(require.main===module){
 if(process.argv[2]==='--fixtures'){
    const cases=JSON.parse(fs.readFileSync(0));
    for(const [events,width,tests] of cases)for(const [t,value] of tests)assert.equal(merge(events,t,width*1000),value);
    console.log('Union replay',cases.length)
 }else{
    const doc=load('job_coverage'),series=doc.curve;
    assert.equal(series.length,32);assert(series.every((v,i)=>good(v)&&(!i||v<=series[i-1])));
    const fromCurve=t=>series.reduce((a,x,i)=>a+x*Math.max(0,Math.min(1000,t-i*1000)),0);
    equivalent(doc.analysis,summarize(fromCurve));
    if(process.argv[2]){
       const result=trace(process.argv.slice(2));
       equivalent(doc.analysis,result.analysis);
       assert.deepEqual(doc.meters,result.meters);assert.deepEqual(doc.curve,result.curve)
    }
    console.log(doc.analysis)
 }
}
module.exports={merge,trace,sensor};

