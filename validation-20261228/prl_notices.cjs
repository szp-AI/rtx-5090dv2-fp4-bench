'use strict';
const fs=require('node:fs'),P=require('node:path'),zip=require('node:zlib'),a=require('node:assert/strict');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const read=f=>JSON.parse(fs.readFileSync(f));
const doc=read(P.join(__dirname,'prl_notices.json'));
const ns=1000000000n,unit=2n**53n;
function canon(x){
 if(Array.isArray(x))return x.map(canon);
 if(!x||typeof x!=='object')return x;
 return Object.fromEntries(Object.keys(x).sort().map(k=>[k,canon(x[k])]))
}
function checkBase(q){
 a.equal(q.schema,'submit-notices-1');a.equal(q.unit,Number(unit));a.equal(q.target,400);a.equal(q.settlement,null);
 for(const z of Object.values(q.rows)){
    a(Object.values(z).every(v=>Number.isSafeInteger(v)&&v>=0));
    a.equal(z.confirmed+z.lag,z.accepted);
    a.equal(z.optimistic,z.accepted+z.writer+z.ack);
    a.equal(z.need,Number(1n+(400000000000000n*BigInt(z.seconds)-1n)/unit));
    a(z.unknown<=z.writer+z.ack&&z.auth_timeout+z.auth_closed<=z.errors);
 }
 const c=q.incident;
 a.equal(c.resolution_seconds,1);a(c.width>2&&c.runs>0);
 a.deepEqual(c.thresholds.map(t=>t[0]),[100,200,250,300,350,380]);
 a.equal(c.profile.length,3);
 for(const v of c.profile){
    a.equal(v.length,9);a(v.every(n=>Number.isSafeInteger(n)&&n>=0));
    a(v[1]<=v[0]&&v[2]<=v[0]&&v[4]<=v[3]&&v[8]>=v[7]&&v[7]>0)
 }
 a.equal(c.low_samples,c.thresholds[3][1]);
 a.equal(c.profile[1][1],c.thresholds[3][2]);
 a.equal(c.low_samples,c.profile.reduce((u,r)=>u+r[1],0));
 for(let k=1;k<6;k++)for(const i of [1,2])a(c.thresholds[k][i]>=c.thresholds[k-1][i])
}
function records(folder,d,doc){
 const key=sha(JSON.stringify(canon(doc)));a.equal(d.source,key);a.equal(d.schema,'unresolved-v1');
 const config=read(P.join(folder,'plan.json')),endpoint=read(P.join(folder,'endpoint.json'));
 a.equal(d.version+d.epoch,config.epoch);a.equal(d.meter+d.epoch,config.meter_begin);
 a.equal(endpoint.utc,d.epoch+d.right);a.equal(d.hours,endpoint.hours);a(d.hours>=3);
 const marks=[],acks=[],jobs=[];
 for(const [i,v] of doc.parts.entries()){
    const errors=[],seen=[];
    let t0=v.first;
    for(const [t,k,x,y]of d.parts[i]){
       a([t,x,y].every(v=>Number.isSafeInteger(v)&&v>=0));
       a(t>=t0&&t<=v.last);t0=t;
       a(['unknown','warning','auth_closed','closed','auth_timeout','other'].includes(k));
       if(k!=='unknown'&&k!=='warning')errors.push([t,k.endsWith('closed')?'closed':'error']);
       a.equal(x+y>0,k==='unknown');
       marks.push([t,k,x,y])
    }
    let n=0;
    for(const [t,k]of v.outcomes){
       if(k==='error'||k==='closed')seen.push([t,k]);
       if(k==='ok')n++;
       acks.push([t,k,k==='ok'&&n<=v.reports.at(-1)[2]])
    }
    a.deepEqual(seen,errors);
    for(const t of v.jobs)jobs.push(t)
 }
 a.equal(d.parts.length,doc.parts.length);
 function tally(left,right){
    const r={seconds:right-left,accepted:0,confirmed:0,stale:0,invalid:0,errors:0,auth_timeout:0,auth_closed:0,other_warning:0,unknown:0,ack:0,writer:0};
    for(const [t,k,s]of acks)if(t>left&&t<=right){
       if(k==='ok'){r.accepted++;r.confirmed+=Number(s)}
       else if(k==='stale'||k==='invalid')r[k]++;else r.errors++
    }
    for(const [t,k,x,y]of marks)if(t>left&&t<=right){
       if(k==='unknown'){r.unknown++;r.ack+=x;r.writer+=y}
       if(k==='auth_timeout'||k==='auth_closed')r[k]++;
       if(k==='warning')r.other_warning++
    }
    r.optimistic=r.accepted+r.ack+r.writer;r.lag=r.accepted-r.confirmed;
    r.need=Number(1n+(400000000000000n*BigInt(right-left)-1n)/unit);
    return r
 }
 const day=t=>tally(t,t+86400),m=d.meter,end=d.right;
 const rows={fixed:day(d.fixed),recovery:day(d.recovery),sample3:tally(m,m+10800),latest:day(end-86400),
             version:tally(d.version,end),power:tally(m,m+d.hours*3600)};
 if(end>=d.version+86400)rows.first=day(d.version);
 if(end>=m+82800)rows.latter=day(m-3600);
 return {rows,acks,marks,jobs}
}
function csv(f){
 const v=fs.readFileSync(f,'ascii').trim().split(/\r?\n/),keys=v.shift().split(',');
 return v.map(t=>{const words=t.split(',');a.equal(words.length,keys.length);return words})
}
function study(folder,d,events){
 const {marks,acks,jobs}=events;
 const notice=marks.filter(([t,k,x])=>t>d.meter&&t<=d.meter+10800&&k==='unknown'&&x);
 a.equal(notice.length,1);
 const t=notice[0][0],u=BigInt(t+d.epoch)*ns;
 const beforeAfter=seq=>[t-Math.max(...seq.filter(x=>x<t)),Math.min(...seq.filter(x=>x>t))-t];
 const job=beforeAfter(jobs),width=job[1],okSeq=acks.filter(x=>x[1]==='ok').map(x=>x[0]);
 const ok=beforeAfter(okSeq);
 const times=[t,...marks.filter(([y,k])=>k==='auth_timeout'&&y>t&&y<=t+width).map(x=>x[0]),t+width];
 const timeout_gaps=times.slice(1).map((x,i)=>x-times[i]);
 const raw=fs.readFileSync(P.join(folder,'meter/method.json'),'utf8');
 const start=BigInt(raw.match(/"utc_origin_ns"\s*:\s*(\d+)/)[1]);
 const power=csv(P.join(folder,'meter/power.csv')).map(r=>({
    date:start+BigInt(r[15])-u,duration:BigInt(r[3])-BigInt(r[1]),energy:Number(r[4]),
    average:Number(r[7]),util:Number(r[11]),valid:r[5]==='400000'&&r[6]==='400000'
 }));
 const stage=csv(P.join(folder,'status.csv')).map(x=>[BigInt(x[3])-u,Number(x[4])]);
 const inBand=(z,l,h)=>BigInt(l)*ns<z&&z<=BigInt(h)*ns;
 const view=power.filter(v=>inBand(v.date,d.meter-t,d.meter+10800-t));
 const low_runs=[];
 let hold=0;
 for(const v of view){
    if(v.average<300000)hold++;
    else if(hold){low_runs.push(hold);hold=0}
 }
 if(hold)low_runs.push(hold);
 const thresholds=[100,200,250,300,350,380].map(v=>{
    const low=view.filter(x=>x.average<1000*v);
    return [v,low.length,low.filter(x=>inBand(x.date,0,width)).length]
 });
 function bounds(s){
    const t0=BigInt(s)*ns;
    const a0=power.findLast(v=>v.date<t0-1050000000n),a1=power.find(v=>v.date-v.duration>t0+1050000000n);
    a(a0&&a1&&a0.energy<=a1.energy);return [a0.energy,a1.energy]
 }
 const profile=[-1,0,1].map(j=>{
    const lo=j*width,hi=lo+width;
    const sub=power.filter(v=>inBand(v.date,lo,hi));
    a(sub.every(x=>x.valid));const visits=stage.filter(x=>inBand(x[0],lo,hi));
    const b=bounds(lo),e=bounds(hi);
    return [sub.length,sub.filter(x=>x.average<300000).length,sub.filter(x=>x.util<90).length,
       visits.length,visits.filter(x=>!x[1]).length,jobs.filter(x=>x>t+lo&&x<=t+hi).length,
       okSeq.filter(x=>x>t+lo&&x<=t+hi).length,e[0]-b[1],e[1]-b[0]]
 });
 return {width,profile,thresholds,job,ok,low_runs,timeout_gaps,resolution_seconds:1}
}
function verify(q,folder,side,report){
 checkBase(q);
 if(!folder)return true;
 const d=read(side),raw=JSON.parse(zip.gunzipSync(fs.readFileSync(P.join(folder,'mining.json.gz'))));
 const events=records(folder,d,raw),rows=events.rows,incident=study(folder,d,events);
 const {job,ok,low_runs,timeout_gaps,...frozen}=incident;
 frozen.low_samples=low_runs.reduce((a,b)=>a+b,0);frozen.runs=low_runs.length;
 a.deepEqual(frozen,q.incident);
 a.deepEqual(q.rows,{fixed:rows.fixed,recovery:rows.recovery,sample3:rows.sample3});
 const value={schema:q.schema,unit:q.unit,target:400,settlement:null,rows,incident};
 if(report)a.deepEqual(value,read(report));
 return value
}
if(require.main===module){
 verify(doc,...process.argv.slice(2));console.log('PRL pending notices.',process.argv[2]?'Ledger, interruptions, power and status aligned.':'Published sensitivity checked.')
}
module.exports={verify,doc,records,study};
