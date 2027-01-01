// Independent clock projection and ordered endpoint counts. Never reads private files without explicit paths.
'use strict'
const fs=require('node:fs'),A=require('node:assert/strict'),crypto=require('node:crypto'),path=require('node:path')
const ancestor=path.join(__dirname,fs.existsSync(path.join(__dirname,'../r121'))?'../r121':'../release/r121')
const j=require(path.join(ancestor,'check121.cjs'))
const unit=1e7,day=86400*unit,need=3837,end=946664
function upper(a,x){
  let lo=0,hi=a.length
  while(lo<hi){let mid=(lo+hi)>>1;if(a[mid]>x)hi=mid;else lo=mid+1}
  return lo
}
function histogram(a,b,width,stop){
  const time=t=>upper(a,t)-upper(b,t-width)
  let high=-1,n=0
  const edges=[...new Set([width,...a,...b.map(v=>v+width),stop+1].filter(t=>t>=width&&t<=stop+1))].sort((a,b)=>a-b)
  for(let j=1;j<edges.length;j++){
    const count=time(edges[j]-1)
    A.equal(time(edges[j-1]),count)
    if(count>high){high=count;n=0}
    if(count===high)n+=edges[j]-edges[j-1]
  }
  return [high,n]
}
function projection(obj){
  const steps=obj.step_ticks
  A.equal(obj.scale,unit);A.equal(obj.through,end)
  const segments=[]
  let elapsed=0,from=0
  for(const [t,v] of [...steps,[end*unit,end*unit]]){
    A(Number.isSafeInteger(t)&&Number.isSafeInteger(v)&&from<=t&&v>=0)
    segments.push([elapsed,elapsed+t-from,from])
    elapsed+=t-from;from=v
  }
  function extrema(t,error) {
    let lo=Infinity,hi=-Infinity
    for(let [a,b,c] of segments) {
      const x=a+t-error-c,y=x+2*error
      if(y<a||x>b)continue
      lo=Math.min(lo,Math.max(a,x));hi=Math.max(hi,Math.min(b,y))
    }
    A(Number.isSafeInteger(lo)&&Number.isSafeInteger(hi)&&lo<=hi)
    return [lo,hi]
  }
  function first(t){const [l,r]=extrema(t,0);A.equal(l,r);return l}
  function clock(t){const x=segments.filter(([a,b])=>a<=t&&t<=b);A.equal(x.length,1);return t-x[0][0]+x[0][2]}
  const intervals={},axes={}
  function add(k,l,r,a,b){
    intervals[k]=[l,r,a,b]
    axes[k]={utc:r-l,elapsed:b-a,utc_actual:first(r)-first(l),left_shift:clock(a)-l,right_shift:clock(b)-r}
  }
  const u=687464*unit,v=718151*unit,w=761117*unit
  for(const [k,x,n] of [['restore',u,3],['switch',v,2],['follow',w,1]])
    for(let i=0;i<n;i++) add(k+(i+1),x+i*day,x+(i+1)*day,first(x)+i*day,first(x)+(i+1)*day)
  add('three',u,u+3*day,first(u),first(u)+3*day)
  add('restore_switch',v,u+day,first(v),first(u)+day)
  add('switch_follow',w,v+day,first(w),first(v)+day)
  function evaluate(points){
    const times=points.map(t=>t*unit).sort((a,b)=>a-b)
    const utc={}
    for(const [k,[l,r]] of Object.entries(intervals))utc[k]=upper(times,r)-upper(times,l)
    const margins=[0,1,60].map(seconds=>{
      const limits=times.map(t=>extrema(t,seconds*unit))
      const sorted=j=>limits.map(v=>v[j]).sort((x,y)=>x-y)
      const a=sorted(0),b=sorted(1)
      const widths=limits.map(([x,y])=>y-x)
      const fixed={}
      for(const [k,[l,r,x,y]] of Object.entries(intervals))
        fixed[k]=[upper(b,y)-upper(a,x),upper(a,y)-upper(b,x)]
      const peak={guaranteed:histogram(b,a,day,elapsed),possible:histogram(a,b,day,elapsed)}
      let fewest_ticks=Infinity
      for(let i=need-1;i<a.length;i++)fewest_ticks=Math.min(fewest_ticks,a[i]-b[i-need+1]+1)
      A(fewest_ticks>Math.max(...widths))
      return {seconds,max_width:Math.max(...widths),ambiguous:widths.filter(n=>n>0).length,peak,fewest_ticks,fixed}
    })
    return {records:points.length,utc,margins}
  }
  return {axes,evaluate,elapsed}
}
function privateCheck(head,tail,file,record){
  const data=j.merge(head,tail,end),p=JSON.parse(fs.readFileSync(file))
  const {axes,evaluate,elapsed}=projection(p)
  A.deepEqual(axes,record.axes)
  A.equal(elapsed,record.elapsed);A.equal(p.step_ticks.length,record.steps)
  A.equal(crypto.createHash('sha256').update(JSON.stringify(p.step_ticks)).digest('hex'),record.clock_digest)
  const confirmed=[],accepted=[],all_replies=[]
  for(const part of data){
    let remaining=part.reports.at(-1)[3]
    for(const [t,k] of part.events){
      const hit=k===0 && remaining-- > 0
      if(t<=0||t>end)continue
      if(k<3)all_replies.push(t)
      if(k===0)accepted.push(t)
      if(hit)confirmed.push(t)
    }
  }
  for(const [k,t] of Object.entries({confirmed,accepted,all_replies}))
    A.deepEqual(record.histories[k],evaluate(t))
}
function verify(d){
  A.equal(d.schema,133);A.equal(d.goal,need);A.equal(d.day,day);A.equal(d.wall,end*unit)
  A.equal(d.unit,unit);A.equal(d.independent_pool,null)
  const parent=JSON.parse(fs.readFileSync(path.join(ancestor,'history121.json')))
  const history=Object.values(d.histories)
  for(const [name,x] of Object.entries(d.histories)){
    A.deepEqual(x.margins.map(v=>v.seconds),[0,1,60])
    A.equal(x.utc.restore1+x.utc.restore2+x.utc.restore3,x.utc.three)
    const slot={confirmed:2,accepted:1,all_replies:1}[name]
    for(let i=0;i<3;i++){
      const r=parent.intervals['d'+(i+1)]
      A.equal(x.utc['restore'+(i+1)],r[slot]+(name==='all_replies'?r[3]+r[4]:0))
    }
    for(const [i,r] of x.margins.entries()){
      const z=r.peak
      A(z.guaranteed[0]<=z.possible[0]&&z.possible[0]<need&&r.fewest_ticks>day)
      if(i){
        const p=x.margins[i-1]
        A(p.fewest_ticks>=r.fewest_ticks&&p.peak.guaranteed[0]>=z.guaranteed[0]&&p.peak.possible[0]<=z.possible[0])
      }
      for(const [low,high] of Object.values(r.fixed))A(low>=0&&high>=low)
    }
  }
  A.equal(history.length,3)
}
if(require.main===module){
  const record=JSON.parse(fs.readFileSync(path.join(__dirname,'elapsed133.json')))
  verify(record)
  const args=process.argv.slice(2)
  if(args.length){
    A.equal(args.length,4);A.equal(args[0],'--records')
    privateCheck(...args.slice(1),record)
  }
  console.log('R133',args.length?'ordered endpoint replay':'summary invariants','passed')
}
module.exports={projection,histogram,verify}
