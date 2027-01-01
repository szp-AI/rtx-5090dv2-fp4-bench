'use strict';
// Independent checks over local, numeric exports. Never query the system clock or a provider.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),a=require('node:assert/strict');
const U=1e7,W=86400*U,order=(p,q)=>p-q,cap=5e5;
function projection(events,end){
  let elapsed=0,prev=0,spans=[];
  for(let [x,y] of [...events,[end,end]]){
    a(Number.isSafeInteger(x)&&Number.isSafeInteger(y)&&prev<=x&&y<=end&&x>0&&y>0);
    const width=x-prev;
    spans.push([elapsed,elapsed+width,prev-elapsed]);
    elapsed+=width;prev=y;
  }
  function map(x){
    let min=Infinity,max=-Infinity,parts=0;
    for(const [l,r,c] of spans){
      let i=x-c,j=i+U;
      if(i<=r&&j>=l){parts++;min=Math.min(min,Math.max(l,i));max=Math.max(max,Math.min(r,j))}
    }
    a(parts>0&&min<=max);return [min,max,parts];
  }
  return {map,elapsed}
}
function number(sorted,b){
  let i=0,j=sorted.length;
  while(i<j){let k=Math.floor((i+j)/2);if(sorted[k]<=b)i=k+1;else j=k}
  return i;
}
function maximize(finish,start,span,min,max){
  // Count endpoints at the right, subtract the number at or before the left.
  const score=s=>number(finish,s+span)-number(start,s);
  let best=score(min);
  for(let x of finish)if(x-span>=min&&x-span<=max)best=Math.max(best,score(x-span));
  return best;
}
function tight(finish,start,n,boxes=null){
  // Binary search on width, checking all translated upper endpoints in
  // one monotone scan. finish and start lists can come in different orders.
  a(n>=1&&n<=start.length&&start.length===finish.length);
  function feasible(L) {
    let F=finish,S=start;
    if(boxes){
      // If a whole interval cannot fit, it supplies neither endpoint.
      const fit=boxes.filter(([l,r])=>r-l<L);
      if(fit.length<n)return false;
      if(fit.length<finish.length){
        F=fit.map(x=>x[1]).sort(order);S=fit.map(x=>x[0]).sort(order);
      }
    }
    let count=0;
    for(let i=0;i<F.length;i++){
      while(count<S.length&&S[count]<=F[i]-L)count++;
      if(i+1-count>=n)return true;
    }
    return false
  }
  let low=0,high=Math.max(1,finish.at(-1)-start[0]+1);
  a(feasible(high));
  while(high-low>1){const m=Math.floor((low+high)/2);if(feasible(m))high=m;else low=m}
  return high;
}
function numeric(events,duration,ok,starts){
  const {map,elapsed}=projection(events,duration*U),bands=ok.map(t=>map(t*U));
  const lo=bands.map(r=>r[0]).sort(order),hi=bands.map(r=>r[1]).sort(order);
  const extra_ms=[0,50,1000,2000,5000,30000,60000];
  a(bands.every(([x,y])=>y-x<W-120*U));
  const fixed=starts.map(l=>{
    const [x,y,parts]=map(l*U),[b,c,parts2]=map(l*U+W);
    a(parts===1&&parts2===1&&y-x===U&&c-b===U);
    const marks=events.filter(([u,v])=>u>l*U&&v>l*U&&u<l*U+W&&v<l*U+W);
    const net_ticks=marks.reduce((s,[u,v])=>s+v-u,0);
    a.equal(net_ticks,W+x-b);
    const adjusted=extra_ms.map(ms=>{
      const e=ms*10000;
      return [number(hi,x+W-e)-number(lo,y+e),number(lo,y+W+e)-number(hi,x-e)]
    });
    return {utc:number(ok,l+86400)-number(ok,l),net_ticks,events:marks.length,
       on_boundary:number(ok,l+86400)-number(ok,l+86399),elapsed:adjusted};
  });
  const continuous=extra_ms.map(ms=>{
    const e=ms*10000;
    // s in [U+e,elapsed-W-e]. For guaranteed hits substitute s'=s+e.
    // For possible hits substitute s'=s-e. Both domains are closed.
    return [maximize(hi,lo,W-2*e,U+2*e,elapsed-W),maximize(lo,hi,W+2*e,U,elapsed-W-2*e)]
  });
  const x=tight(lo,hi,3837),y=tight(hi,lo,3837,bands);
  const target_span={receipts:3837,minimum_possible_ticks:x,fixed_subset_ticks:y,
                     extra_each_needed_ticks:Math.max(0,Math.ceil((x-W)/2))};
  return {fixed,continuous,extra_ms,target_span,receipts:ok.length,events:events.length,
          ambiguous:bands.filter(v=>v[2]>1).length,corrected_ticks:duration*U-elapsed,
          negative:events.filter(([x,y])=>x>y).length,positive:events.filter(([x,y])=>x<y).length,
          large:events.filter(([x,y])=>Math.abs(y-x)>cap).length};
}
function verify(root){
 const read=k=>fs.readFileSync(path.join(root,k)),json=k=>JSON.parse(k.endsWith('.gz')?z.gunzipSync(read(k)):read(k));
 const live=fs.existsSync(path.join(root,'histextra.json.gz'));
 const tick=(text,field,second)=>{
    let n=BigInt(text.toString().match(new RegExp('"'+field+'"\\s*:\\s*(\\d+)'))[1]);
    a.equal(n%100n,0n);const d=Number(n/100n-BigInt(second)*10000000n);a(Number.isSafeInteger(d));return d
 };
 const era=live?'histextra.':'',j=live?'jan_meter/snapshots/h0/':'jan_meter/';
 const base=json(era+(live?'json.gz':'mining.json.gz')),start=base.binding.epoch;
 const stats=json(era+'stats.json'),first=start+base.parts[0].reports[0][0];
 const resume=Math.ceil(tick(read('follow/meter/method.json'),'utc_origin_ns',first)/U)+first+5;
 const ref=start+base.parts.filter(p=>start+p.first<=resume-86400).at(-1).first;
 const recent=json(j+'mining.json.gz'),p=json(j+'plan.json'),end=p.first;
 const raw=json('clockjoin/events.json'),events=raw.events.map(d=>[d.old,d.new]);
 a.equal(raw.unit,U);a.equal(raw.duration,end-first);
 const ok=[];
 let prior=0;
 function keep(list,base){
   for(let v of list){
     a(v.first+base>=prior);prior=v.last+base;
     if(!v.reports.length){a(!v.outcomes.length);continue}
     let n=0;
     const [t,,count]=v.reports.at(-1);
     for(let [when,tag] of v.outcomes){
       if(tag!=='ok')continue;
       if(++n>count){a(when>=t);continue}
       a(when<=t);const at=base+when;
       a.notEqual(at,end);
       if(at>first&&at<end)ok.push(at-first)
     }
     a(n>=count);
   }
 }
 keep(base.parts.slice(0,-1).concat(json('session_end.json.gz').tail).filter(p=>p.first+start<ref),start);
 keep(recent.parts.filter(p=>p.jobs.length),ref);
 a(prior>=end+1&&ok.every((x,i)=>!i||ok[i-1]<=x));
 const starts=[start+stats.fixed.left,resume,...json('after224/closed/plan.json').windows.map(x=>x[0])].map(x=>x-first);
 const summary=numeric(events,raw.duration,ok,starts);
 const names=[live?'histextra.':'first/',live?'continuous_power/':'second/','recovery/','follow/meter/',live?'observe224/snapshots/h9/meter/':'observe224/meter/'];
 const meters=names.map(prefix=>{
   const ws=tick(read(prefix+'method.json'),'utc_origin_ns',first);
   const lines=read(prefix+'power.csv').toString().trimEnd().split('\n');
   const labels=lines.shift().trim().split(','),a1=labels.indexOf('wall_delta_ns'),a2=labels.indexOf('exit_ns');
   const wall=[],mono=[];
   for(const s of lines){
     const fields=s.split(',');
     const w=Number(fields[a1])/100+ws,q=Number(fields[a2])/100;
     a(Number.isSafeInteger(w)&&Number.isSafeInteger(q));wall.push(w);mono.push(q);
   }
   const span=wall.at(-1)-wall[0],d=mono.at(-1)-mono[0];
   let net=0,jumps=0,max=0,matches=0;
   const record=events.filter(([x,y])=>Math.min(x,y)>wall[0]&&Math.max(x,y)<wall.at(-1));
   for(const [x,y]of record){
     net+=y-x;
     if(Math.abs(y-x)<=cap)continue;
     jumps++;
     const cand=[];
     for(let i=1;i<wall.length;i++){
       const change=wall[i]-wall[i-1]-mono[i]+mono[i-1];
       if(Math.abs(change)>cap&&wall[i-1]<=x&&wall[i]>=y&&x-wall[i-1]<=2*U&&wall[i]-y<=2*U)cand.push(change);
     }
     a.equal(cand.length,1);max=Math.max(max,Math.abs(cand[0]-y+x))
   }
   for(let i=1;i<wall.length;i++)matches+=Number(Math.abs((wall[i]-mono[i])-(wall[i-1]-mono[i-1]))>cap);
   a.equal(matches,jumps);
   return {samples:lines.length,observed:matches,logged:jumps,max_jump_residual_ticks:max,endpoint_residual_ticks:span-d-net};
 });
 const t=tick(read(j+'plan.json'),'declared_ns',first);
 const post_switch_ticks=events.filter(([x,y])=>Math.min(x,y)>(p.origin-first)*U&&Math.max(x,y)<t).reduce((s,[x,y])=>s+y-x,0);
 const v={...summary,meters,process_drift_s:p.initial_uptime_deviation_s,post_switch_ticks,
      seconds_per_day:86400,minimum:3837,hash_units:'2^53',provider:null};
 a.deepEqual(v,JSON.parse(fs.readFileSync(path.join(__dirname,'clock_span.json'))));
 console.log('Elapsed windows',v.fixed.map(x=>x.elapsed[0]),v.continuous);
 return v;
}
if(require.main===module)verify(process.argv[2]);
module.exports={numeric,projection,maximize,tight,verify};
