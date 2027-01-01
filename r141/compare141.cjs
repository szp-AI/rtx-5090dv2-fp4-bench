'use strict'
// Rebuild placement, time-step correction and optimistic outage scenarios with integer operations.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),z=require('node:zlib')
const ok=require('node:assert/strict'),N=1e9,Q=1000000000n,U=1n<<53n,T=400000000000000n,M=1000000n
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
const integer=x=>Number.isSafeInteger(x)
const ints=(r,n)=>ok(Array.isArray(r)&&r.length===n&&r.every(integer))
const sum=(v,k)=>v.reduce((s,r)=>s+r[k],0)
const mh=(n,d)=>Number(BigInt(n)*U*Q/(BigInt(d)*M))
function read(home){
 const fetch=(f,h)=>{
   const buf=fs.readFileSync(path.join(home,f))
   ok(buf.length<=1048576);ok.equal(sha(buf),h)
   return JSON.parse(z.gunzipSync(buf,{maxOutputLength:4*1024*1024}))
 }
 const expected=JSON.parse(fs.readFileSync(path.join(home,'report141.json'),'utf8'))
 const d=fetch('session141.json.gz',expected.index),rows=[]
 ok(d.parts.length<=40)
 for(const [i,[name,pos,n,hash]] of d.parts.entries()){
    ok.equal(name,'meters'+String(i).padStart(2,'0')+'.json.gz')
    ok.equal(pos,rows.length);ok(n>=1&&n<=2400&&(n===2400||i===d.parts.length-1))
    const series=fetch(name,hash);ok.equal(n,series.length)
    rows.push(...series)
 }
 d.energy=rows;delete d.parts
 return {d,expected}
}
function axes(steps,end){
 const parts=[]
 let delta=0,a=0
 for(const step of steps){
   ints(step,2)
   const [old,now]=step.map(n=>100*n)
   ok(a<=old&&old<end*N&&now>0&&now<end*N)
   parts.push([a,old,delta])
   delta+=old-now;a=now
 }
 parts.push([a,end*N,delta])
 function possible(t){
   const points=parts.filter(([a,b])=>a<=t*N&&t*N<=b).map(v=>t*N+v[2])
   ok(points.length)
   return [Math.min(...points),Math.max(...points)]
 }
 function at(t){
   const [a,b]=possible(t)
   ok.equal(a,b);return a
 }
 function residual(m,w){
   let k=parts.length-1
   while(k>0&&m<parts[k][0]+parts[k][2])k--
   return Math.abs(m-w-parts[k][2])
 }
 return {residual,possible,at,span:end*N+delta}
}
function validate(d,c){
 const {events:e,tables:v,status:s,jobs:j,duration:h,energy:p}=d
 ok.deepEqual(Object.keys(d).sort(),'duration energy events jobs kind schema share status steps tables version'.split(' '))
 ok(d.kind==='PRL relative readings'&&d.schema===141&&d.version==='2.24.0'&&d.share===String(U))
 ok(integer(h)&&h%3600===0&&h>=10800&&h<=82800)
 ok(v.length>=2&&s.length===h/30&&p.length>2&&e.length&&j.length)
 const good=[0],bad=[0]
 e.forEach((r,i)=>{
   ints(r,2)
   ok(r[1]>=0&&r[1]<=4&&(!i||e[i-1][0]<=r[0]))
   good.push(good[i]+Number(r[1]===0));bad.push(bad[i]+Number(r[1]===2))
 })
 const valid=(t,i)=>ok(0<=i&&i<=e.length&&(!i||e[i-1][0]<=t)&&(i===e.length||t<=e[i][0]))
 ok(-70<=v[0][0]&&v[0][0]<0&&v[1][0]>0&&v[0][1]===0&&v.at(-2)[0]<=h&&h<v.at(-1)[0]&&v.at(-1)[0]<=h+70&&v.at(-1)[1]===e.length)
 v.forEach((r,k)=>{
   ok(r.length===5);ints(r.slice(0,4),4)
   const [t,i,g,x,y]=r
   valid(t,i);ok(good[i]===g&&bad[i]===x&&(y===null||integer(y)&&y>0&&y<1e6))
   if(k)ok(t>v[k-1][0]&&t<=v[k-1][0]+70&&i>=v[k-1][1])
 })
 j.forEach((r,i)=>{
   ints(r,2);valid(...r)
   ok(r[0]>=0&&r[0]<=h&&(!i||j[i-1][0]<=r[0]&&j[i-1][1]<=r[1]))
 })
 ok(p[0][1]>-2*N&&p[0][3]<=0&&p[1][3]>0&&p[0][5]===0)
 ok(p.at(-2)[1]<c.span&&p.at(-1)[1]>=c.span&&p.at(-1)[1]<c.span+2*N)
 let gap=0,skew=0,client=0,prev=null,ties=0,miss=0,left=0
 p.forEach((r,i)=>{
   ints(r,15)
   const [k,a,b,z,w,en,limit,actual,p1,p2,temp,u,sm,mem,f]=r
   ok(k===i&&a<=b&&b<=z&&z-a<N/2&&actual===400000&&limit===actual&&p1>0&&p1<2e6&&p2>0&&p2<2e6)
   ok(temp>0&&temp<120&&u>=0&&u<=100&&sm>0&&sm<30000&&mem>0&&mem<30000&&f>=0)
   skew=Math.max(skew,c.residual(z,w))
   if(i){
     ok(a>p[i-1][3]&&en>=p[i-1][5])
     gap=Math.max(gap,z-p[i-1][1])
   }
 })
 s.forEach((r,i)=>{
   ints(r,r[4]===1?17:5)
   const [k,a,b,t,flag,up,g,x,y,fee,w,temp,u,core,mem,ping,connected]=r
   ok(k===i&&(flag===1||flag===0)&&a>0&&a<=b&&b<c.span&&b-a<5*N&&(!i||a>s[i-1][2]))
   ok(Math.floor(t/N)===15+30*i)
   client=Math.max(client,c.residual(a,t))
   if(!flag){miss++;return}
   ok(up>=0&&Math.abs(a-s[0][1]-up*N)<2*N&&(!prev||up>=prev[5]&&g>=prev[6]&&x>=prev[7]))
   prev=r
   ok(y>=0&&y<1e15&&fee===200&&w>=0&&w<2000&&temp>=0&&temp<120&&u>=0&&u<=100)
   ok(core>=0&&core<30000&&mem>=0&&mem<30000&&ping>=0&&ping<=30000&&[0,1].includes(connected))
   while(left<e.length&&e[left][0]<Math.floor(t/N))left++
   let cursor=left,found=false
   for(;;){
      if(good[cursor]===g&&bad[cursor]===x)found=true
      if(cursor===e.length||e[cursor][0]>Math.floor((t+b-a)/N))break
      cursor++
   }
   ok(found);if(cursor>left)ties++
 })
 ok(s[0][4]===1&&s[0][5]===0&&gap<2*N&&skew<N/20&&client<N/20)
 return {samples:p.length,polls:s.length,missing:miss,tables:v.length,shared_seconds:ties,max_meter_gap_ns:gap,
         max_meter_clock_error_ns:skew,max_status_clock_error_ns:client,steps:d.steps.filter(([a,b])=>a!==b).length,elapsed_ns:c.span}
}
function merge(ranges){
 const steps=new Map()
 for(const [a,b] of ranges){
   ok(a<=b)
   steps.set(a,(steps.get(a)||0)+1)
   steps.set(b,(steps.get(b)||0)-1)
 }
 let depth=0,start,answer=[]
 for(const [t,v] of [...steps].sort((x,y)=>x[0]-y[0])){
    const n=depth+v
    ok(n>=0)
    if(!depth&&n)start=t
    if(depth&&!n)answer.push([start,t])
    depth=n
 }
 ok.equal(depth,0)
 return answer
}
const seconds=(iv,a,b)=>iv.reduce((tot,[u,w])=>tot+Math.max(0,Math.min(w,b)-Math.max(u,a)),0)
function windows(d,c){
 const e=d.events,p=d.energy,h=d.duration
 const job=[],accept=[],hardware=[],missing=[],slow=[]
 const lo=x=>c.possible(Math.max(x,0))[0],hi=x=>c.possible(Math.min(h,x+1))[1]
 for(const [i,[t,v]] of e.entries()){
   if(t<0||t>h||v<3)continue
   const r=d.jobs.find(a=>a[1]>i)
   let hit=h
   for(let j=i+1;j<e.length;j++)if(e[j][1]===0){hit=Math.min(h,e[j][0]);break}
   job.push([lo(t),hi(r?r[0]:h)]);accept.push([lo(t),hi(hit)])
 }
 for(const [i,v] of p.entries()){
    if(v[11]>=95&&v[13]>=13000&&!(v[14]&232))continue
    hardware.push([Math.max(0,p[Math.max(i-1,0)][1]),Math.min(c.span,p[Math.min(i+1,p.length-1)][3])])
 }
 for(const v of d.status){
    const interval=[Math.max(0,v[1]-30*N),Math.min(c.span,v[2]+30*N)]
    if(v[4]!==1||v[16]!==1)missing.push(interval)
    else if(v[8]<260e12||v[15]>1000)slow.push(interval)
 }
 for(const [t,,,,y] of d.tables)if(t>=0&&t<=h&&y===null)missing.push([lo(t-60),hi(t+60)])
 const union=merge([...job,...accept,...hardware,...missing])
 return {job:merge(job),accept:merge(accept),hardware:merge(hardware),missing:merge(missing),slow:merge(slow),
         union,expanded:merge([...union,...slow])}
}
function windowResult(d,c,r,a,b){
 const t=c.at(a),u=c.at(b),span=BigInt(u-t),p=d.energy
 const counts=[0,0,0,0,0];for(const [x,k] of d.events)if(x>a&&x<=b)counts[k]++
 const [accepted,stale,invalid,closed,other]=counts
 const all=accepted+stale+invalid
 const q=d.status.filter(x=>a*N<=x[3]&&x[3]<b*N)
 const active=q.filter(x=>x[4]&&x[16])
 const outside=active.filter(v=>!seconds(r.expanded,v[1],v[2]))
 const avg=s=>s.length?Number(s.reduce((n,v)=>n+BigInt(v[8]),0n)/(BigInt(s.length)*M)):null
 const rates=active.map(v=>v[8]).sort((a,b)=>a-b),n=rates.length
 const selected=p.filter(v=>t<=v[2]&&v[2]<u)
 ok(active.length>0&&q.length*30===b-a&&selected.length>1)
 const before=s=>p.findLast(v=>v[3]<=s)[5],after=s=>p.find(v=>v[1]>=s)[5]
 const inner=BigInt(before(u)-after(t)),outer=BigInt(after(u)-before(t))
 ok(0n<=inner&&inner<=outer)
 const touched_ns=Object.fromEntries(Object.entries(r).map(([k,v])=>[k,seconds(v,t,u)]))
 ok(touched_ns.union<=touched_ns.expanded&&BigInt(touched_ns.expanded)<span)
 function scenario(ns){
   return {add_mhs:Number((BigInt(all)*U*Q+BigInt(ns)*T)/(span*M)),retain_mhs:mh(all,span-BigInt(ns))}
 }
 const max=k=>selected.reduce((a,v)=>Math.max(a,v[k]),0)
 return {window:[a,b],elapsed_ns:Number(span),accepted,stale,invalid,closed,other,
         required:Number((T*span+U*Q-1n)/(U*Q)),
         accepted_mhs:mh(accepted,span),nominal_mhs:mh(accepted,(b-a)*N),all_mhs:mh(all,span),
         polls:q.length,online:n,unavailable:q.filter(v=>v[4]===0).length,api_mhs:avg(active),api_peak_mhs:Math.floor(rates.at(-1)/1e6),
         api_median_mhs:Math.floor((rates[(n-1)>>1]+rates[n>>1])/2e6),outside_count:outside.length,outside_mhs:avg(outside),
         energy_mJ:[Number(inner),Number(outer)],power_mW:[Number(inner*Q/span),Number((outer*Q+span-1n)/span)],
         power_points:selected.length,max_avg_mW:max(8),max_instant_mW:max(9),peak_C:max(10),
         low_util:selected.filter(v=>v[11]<95).length,flag4:selected.filter(v=>v[14]&4).length,
         touched_ns,union:scenario(touched_ns.union),expanded:scenario(touched_ns.expanded)}
}
function compute(d){
 const c=axes(d.steps,d.duration)
 const check=validate(d,c),interruptions=windows(d,c)
 const hours=[]
 for(let x=0;x<d.duration;x+=3600)hours.push(windowResult(d,c,interruptions,x,x+3600))
 const all=windowResult(d,c,interruptions,0,d.duration)
 for(const k of 'elapsed_ns accepted stale invalid closed other polls online unavailable power_points low_util flag4'.split(' '))
    ok.equal(sum(hours,k),all[k])
 for(const k of Object.keys(interruptions))ok.equal(sum(hours.map(v=>v.touched_ns),k),all.touched_ns[k])
 return {check,all,hours,interruptions,settlement:false,causal_effect:null,change_to_device:null,long_term_verdict:null}
}
function verify(dir){
 const {d,expected}=read(dir)
 const result=compute(d)
 ok.deepEqual(result,expected.analysis)
 console.log('PRL observed',result.all.elapsed_ns,'ns',result.all.accepted,'accepted',result.all.accepted_mhs,'MH/s')
 return d
}
if(require.main===module)verify(__dirname)
module.exports={compute,verify,read,axes,merge}
