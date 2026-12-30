'use strict';
// Independent certificate. Iterate possible starts backwards and keep the
// best eligible right endpoint for the reported rational slope.
const a=require('node:assert/strict'),fs=require('node:fs'),P=require('node:path'),zip=require('node:zlib');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const root=__dirname;
const load=f=>JSON.parse(fs.readFileSync(P.join(root,f+'.json')));
const T=10**9,ops=70093866270720,periods=[1,10,60,300,900,1800];
function states(times,samples,stop){
  const map=new Map();
  const point=t=>{if(!map.has(t))map.set(t,[0,null,null]);return map.get(t)};
  point(0);point(stop+1);
  let last=-Infinity,value=-1,after=0;
  for(const [x,y,v]of samples){
     a(last<x&&x<=y&&v>=value);value=v;last=y;
     if(y<=stop)point(Math.max(y,0))[1]=v;
     if(x>=0){
        if(after<=stop)point(after)[2]=v;
        after=x+1;
     }
  }
  let time=0;
  for(const t of times){a(Number.isSafeInteger(t)&&t>=time&&t>0&&t<=stop);point(t)[0]++;time=t}
  const keys=[...map.keys()].sort((x,y)=>x-y),res=[];
  let n=0,lo=null,hi=null;
  for(let j=0;j+1<keys.length;j++){
     const t=keys[j],[delta,l,h]=map.get(t);
     n+=delta;if(l!==null)lo=l;if(h!==null)hi=h;
     a(lo!==null&&hi!==null&&lo<=hi);
     res.push([t,keys[j+1]-1,n,lo,hi]);
  }
  a.equal(res.at(-1)[1],stop);
  return res
}
function witness(x,y){return [y[2]-x[2],y[3]-x[4],y[4]-x[3],y[1]-x[0]]}
function proof(rows,width,optimistic,report){
  const start=optimistic?4:3,finish=7-start;
  const num=BigInt(report[0]),den=BigInt(report[optimistic?1:2]);
  const score=(r,k)=>BigInt(r[2])*den-num*BigInt(r[k]);
  let ptr=rows.length-1,peak=null,found=false,eq=false;
  const byEnd=new Map(rows.map(r=>[r[1],r]));
  for(let j=rows.length-1;j>=0;j--){
     const x=rows[j];
     while(ptr>=0&&rows[ptr][1]>=x[0]+width){
        const s=score(rows[ptr],finish);ptr--;
        if(peak===null||s>peak)peak=s
     }
     if(peak===null)continue;
     a(rows[ptr+1][finish]>x[start]);
     const gap=peak-score(x,start);a(gap<=0n,'better interval');
     if(gap===0n){
       eq=true;
       const y=byEnd.get(x[0]+report[3]);
       if(y&&report[3]>=width&&witness(x,y).every((v,i)=>v===report[i]))found=true
     }
  }
  a(found&&eq,'ratio not attained')
}
function checkLongest(list,record){
    const [no,yes]=record.crossing;
    const score=(r,k)=>BigInt(r[2])*BigInt(ops)*400n-BigInt(r[k])*3352n*1000000000n;
    a.equal(no,null);a(yes.length===4&&yes.every(x=>Number.isSafeInteger(x)&&x>0));
    a(yes[1]<=yes[2]&&yes[3]>=T&&yes[3]<10*T);
    a(score([0,0,yes[0],yes[1]],3)>=0n);
    a(BigInt(yes[0])*BigInt(ops)<3352000n*BigInt(yes[3]));
    if(!list)return;
    const ends=new Map(list.map(r=>[r[1],r]));
    let got=false;
    for(const x of list){
        const y=ends.get(x[0]+yes[3]);
        if(y&&witness(x,y).every((v,i)=>v===yes[i])){got=true;break}
    }
    a(got,'missing pass');
    for(const [left,gap] of [[3,T],[4,yes[3]+1]]){
        let j=list.length-1,best=null;
        for(let i=list.length-1;i>=0;i--){
            const x=list[i];
            while(j>=0&&list[j][1]>=x[0]+gap){
                const r=score(list[j--],7-left);
                if(best===null||r>best)best=r;
            }
            if(best!==null)a(best<score(x,left),'unexpected passing interval')
        }
    }
}
function validate(d,dir){
 a.equal(d.format,'joint-eff-2');a.equal(d.sparse_ops,ops);a.equal(d.goal,3352);
 a(d.qualified===null&&d.new_runs===0&&d.watts===400);
 const g=load('gap_comparison'),e=load('energy_sweep');
 for(const key of ['immediate','deferred']){
   const record=d.runs[key],tag=g[key],old=key==='immediate';
   const edges=old?[e.endpoints.lower_mJ,e.endpoints.upper_mJ]:tag.monitor.energy_mJ;
   a.deepEqual(record.total,[tag.shots,...edges,tag.elapsed_ns]);
   const length=record.total[3];a.deepEqual(record.rows.map(r=>r[0]),periods);
   let list=null;
   if(dir){
     const read=name=>zip.gunzipSync(fs.readFileSync(P.join(dir,name+'.json.gz')));
     const payload=read(old?'stream_main/times':'late_watch/duration');a.equal(sha(payload),tag.source);
     const raw=old?read('stream_main/run'):payload;
     if(old)a.equal(sha(raw),e.source);
     const q=JSON.parse(raw),origin=old?q.origin_ns:q.segment.start_ns;
     const times=old?JSON.parse(payload).map(x=>x[6]):q.segment.rows.map(x=>x[7]-origin);
     a.equal(times.length,tag.shots);
     a.equal(length,old?q.elapsed_ns:q.segment.end_ns-origin);
     const obs=q.samples.map(v=>{
       const at=v.start_ns-origin;
       if(at>=0&&at<=length)a(v.limit===400&&v.enforced===400);
       return [v.e0_ns-origin,v.e1_ns-origin,v.delta_mJ]
     });
     list=states(times,obs,length);
     a.equal(list.length,record.states);
     a.deepEqual(witness(list[0],list.at(-1)),record.total);
   }
   checkLongest(list,record);
   let last=null;
   for(const [w,low,high]of record.rows){
      for(const v of [low,high]){
          a(v.length===4&&v.every(y=>Number.isSafeInteger(y)&&y>0));
          a(v[1]<=v[2]&&v[0]<=tag.shots&&v[3]>=w*T&&v[3]<=length);
      }
      a(BigInt(low[0])*BigInt(high[1])<=BigInt(high[0])*BigInt(low[2]));
      if(last)for(const [i,cur]of [low,high].entries()){
         const prev=last[i];a(BigInt(prev[0])*BigInt(cur[2-i])>=BigInt(cur[0])*BigInt(prev[2-i]));
      }
      last=[low,high];
      if(list){proof(list,w*T,false,low);proof(list,w*T,true,high)}
      const diff=BigInt(high[0])*BigInt(ops)*400n-BigInt(high[1])*3352n*1000000000n;
      a(w===1?diff>0n:diff<0n);
   }
 }
}
if(require.main===module){
 const table=JSON.parse(fs.readFileSync(P.join(__dirname,'joint_energy.json')));
 validate(table,process.argv[2]);
 console.log('Joint energy bounds.',process.argv[2]?'All 24 bounds and two longest-interval certificates passed.':'Published arithmetic checked.')
}
module.exports={states,witness,proof,validate};
