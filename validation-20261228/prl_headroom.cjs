'use strict';
// Second path. Scan each window backwards so the next strictly later job is
// already known. Convert the credited time directly to a BigInt operation count.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const DAY=86400,UNIT=1n<<53n,GOAL=400000000000000n,S=1000000000000n;
function gather(parts,start,end){
  const jobs=[],outcomes=[];
  for(const q of parts){
    for(const j of q.jobs)if(j>start&&j<=end)jobs.push(j);
    for(const [t,k,l] of q.outcomes)if(t>start&&t<=end)outcomes.push([t,k,l]);
  }
  let idx=jobs.length,next=end;
  const row={job_count:idx,outcomes:[0,0,0],ok_ms:0,other_ms:0,restart_credit_s:0};
  for(let j=outcomes.length-1;j>=0;j--){
    const [t,k,l]=outcomes[j];
    if(j>0)assert(outcomes[j-1][0]<=t);
    while(idx>0&&jobs[idx-1]>t)next=jobs[--idx];
    if(['closed','error'].includes(k)){row.outcomes[2]++;row.restart_credit_s+=next+1-t;continue}
    assert(['ok','stale','invalid'].includes(k)&&Number.isSafeInteger(l)&&l>=0);
    row.outcomes[Number(k!=='ok')]++;
    if(k==='ok')row.ok_ms+=l;else row.other_ms+=l
  }
  return row
}
function scenario(x){
  const d=x.day;
  assert(d.length===11&&d[0]===DAY&&d[6]+d[7]+d[8]===DAY);
  assert.deepEqual([d[1],d[2]+d[3],d[5]],x.outcomes);
  const events=BigInt(x.outcomes[0]+x.outcomes[1]);
  const ms=BigInt((DAY-d[8]+x.restart_credit_s)*1000+x.ok_ms+x.other_ms);
  const base=events*UNIT,now=base+GOAL/1000n*ms,plus=now+BigInt(x.job_count)*GOAL;
  const required=BigInt(DAY)*GOAL;
  function t(q){return Number(q)/Number(S*BigInt(DAY))}
  return {confirmed_th:t(BigInt(d[1]-d[10])*UNIT),credited_ms:Number(ms),
          all_replies_th:t(base),credited_at_goal_th:t(now),extra_second_per_job_th:t(plus),
          additional_s_per_job:Math.max(0,Number(required-now))/Number(GOAL*BigInt(x.job_count)),
          reaches_with_credit:now>=required,reaches_plus_job:plus>=required}
}
function actual(input,raw){
  const parts=input.parts,base=JSON.parse(raw),p=base.plan.fixed,days=[];
  const events=parts.flatMap(v=>v.outcomes);
  const earliest=parts[0].reports[0][0];
  for(let l=p;l>=earliest;l-=DAY){
    const r=l+DAY,probe=gather(parts,l,r);
    let active=0,covered=0,area=0,pending=0;
    for(const q of parts){
      active+=Math.max(0,Math.min(r,q.last)-Math.max(l,q.first));
      for(let k=1;k<q.reports.length;k++){
        const [time,v]=q.reports[k];
        const h=Math.max(0,Math.min(r,time)-Math.max(l,q.reports[k-1][0]));
        if(v!==null){covered+=h;area+=h*v}
      }
      const tail=q.reports.at(-1);
      if(tail){
        const accepted=q.outcomes.filter(v=>v[1]==='ok');
        const n=tail[2];
        assert(Number.isSafeInteger(n)&&n>=0&&n<=accepted.length);
        pending+=accepted.slice(n).filter(([t])=>t>l&&t<=r).length;
      }
    }
    const count=k=>events.filter(([t,s])=>s===k&&t>l&&t<=r).length;
    const day=[DAY,count('ok'),count('stale'),count('invalid'),count('closed'),count('closed')+count('error'),
       DAY-active,active-covered,covered,area,pending];
    days.push({day,...probe})
  }
  const fixed=days[0];
  const compare=(a,b)=>{for(let i=0;i<a.day.length;i++){if(a.day[i]!==b.day[i])return a.day[i]-b.day[i]}return 0};
  days.sort(compare);
  assert.deepEqual(days.map(v=>v.day),base.disjoint_unordered);
  assert.deepEqual(fixed.day,base.fixed.outcomes);
  return {schema:'fixed-latency-scenarios/1',source:require('node:crypto').createHash('sha256').update(raw).digest('hex'),
          fixed,disjoint_unordered:days}
}
if(require.main===module){
  if(process.argv[2]==='--fixtures'){
    const q=JSON.parse(fs.readFileSync(0,'utf8'));
    for(const [rows,l,r,answer] of q)assert.deepEqual(gather(rows,l,r),answer);
    console.log('PRL delay checks',q.length)
  }else{
    const raw=fs.readFileSync(path.join(__dirname,'production_days.json'));
    const source=JSON.parse(require('node:zlib').gunzipSync(fs.readFileSync(process.argv[2])));
    const out=actual(source,raw);
    if(process.argv[3]!=='--preview')assert.deepEqual(out,JSON.parse(fs.readFileSync(path.join(__dirname,'prl_headroom.json'))));
    console.log(JSON.stringify({fixed:scenario(out.fixed),credited:out.disjoint_unordered.map(q=>scenario(q).extra_second_per_job_th)}))
  }
}
module.exports={gather,scenario,actual};

