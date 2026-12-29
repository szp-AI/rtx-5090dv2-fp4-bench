'use strict';
// Independent direct time bins, complete receipt groups, energy brackets and ratios.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),z=require('node:zlib');
const {readRun}=require('./check74.cjs'),{windows,same}=require('./independent74.cjs');
const read=name=>JSON.parse(fs.readFileSync(path.join(__dirname,name)));
const catalog=read('catalog74.json'),src=readRun(catalog.duration,'duration');
const d=JSON.parse(z.gunzipSync(src)),report=read('intervals74.json'),stats=read('analysis74.json').duration;
const folder=fs.existsSync(path.join(__dirname,'../r66'))?'../r66':'../release/r66';
const first=read(folder+'/ceilings.json').calculated;
const v=d.segment,ns=v.end_ns-v.start_ns,rows=v.rows,n=rows.length,minute=60000000000;
const rate=(n,t)=>Number(70093866270720n*BigInt(n))/t/1000;
const sum=q=>q.reduce((a,b)=>a+b,0);
const groups=Array.from({length:31},()=>[]),verified=[];
for(let i=0;i<n;i++){
   const r=rows[i],g=Math.floor((r[7]-v.start_ns)/minute);
   assert(0<=g&&g<31);groups[g].push(r);verified.push(rows[i|15][7]-v.start_ns);
}
let at=0,minutes=[];
for(let i=0;i<30;i++){
 const start_ns=i*minute,end_ns=start_ns+minute,x=groups[i],jobs=x.length;
 const events=sum(x.map(r=>r[10]));
 let before,after,inner=[];
 for(const t of d.samples){
   if(t.e1_ns<=v.start_ns+start_ns)before=t;
   if(t.e0_ns>=v.start_ns+end_ns&&!after)after=t;
   if(t.e0_ns>=v.start_ns+start_ns&&t.e1_ns<=v.start_ns+end_ns)inner.push(t);
 }
 const floor=(u,l,r=0n)=>Number((BigInt(u.delta_mJ-l.delta_mJ)*1000000000000n+r)/BigInt(minute));
 minutes.push({start_ns,end_ns,first:at,jobs,events,TOPS:rate(jobs,minute),kernel_TOPS:rate(jobs,events),
   uW:[floor(inner.at(-1),inner[0]),floor(after,before,BigInt(minute-1))],
   observations:inner.length,temp_C:[Math.min(...inner.map(t=>t.C)),Math.max(...inner.map(t=>t.C))],
   flag4:inner.filter(t=>t.flags&4).length});
 at+=jobs;
}
assert.equal(stats.source,catalog.duration.capture);assert.equal(at,stats.completions_before_1800);
const pair=(wall_ns,kernel_ns,count)=>({wall_ns,kernel_ns,count,wall_TOPS:rate(count,wall_ns),event_TOPS:rate(count,kernel_ns),
   mean_elapsed_ns:wall_ns/count,mean_event_ns:kernel_ns/count,difference_ns:(wall_ns-kernel_ns)/count,outside:(wall_ns-kernel_ns)/wall_ns});
const a=pair(first.elapsed_ns,first.event_ns,first.shots),b=pair(ns,sum(rows.map(r=>r[10])),n);
const fastest=rows.reduce((x,q)=>Math.min(x,q[10]),Number.MAX_SAFE_INTEGER);
function diff(f,g){return Number(BigInt(f)*BigInt(n)-BigInt(g)*BigInt(a.count))/(a.count*n);}
const accounting={fastest_ns:fastest,fastest_TOPS:rate(1,fastest),observed_full_gain:b.wall_TOPS/a.wall_TOPS-1,
 required_speed_ratio:3352/b.wall_TOPS,event_ratio:3352/b.event_TOPS,fastest_ratio:3352/rate(1,fastest),
 required_max_ns:70093866270720/3352000,event_change_ns:-diff(a.kernel_ns,b.kernel_ns),
 uncovered_drop_ns:diff(a.wall_ns-a.kernel_ns,b.wall_ns-b.kernel_ns),elapsed_drop_ns:diff(a.wall_ns,b.wall_ns)};
const output={first:a,second:b,minutes,accounting,tail_jobs:groups[30].length,tail_ns:ns-30*minute,
  completed:at,checked_word_count:n*4177920,capture:stats.source,whole_frame_windows:[1000,60000,1800000].map(t=>windows(verified,ns,t))};
same(report,output);console.log('Wall time, energy and 30 minute bins reproduced',n,at);
