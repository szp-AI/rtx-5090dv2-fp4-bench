'use strict'
// Second calculation. Count at every individual integer second using prefix tables.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),crypto=require('node:crypto')
const A=require('node:assert/strict')
const H=86400,START=687464,OLD=755666,LOCAL=383736,CHANGE=718151,DAY3=START+3*H
const unit=1n<<53n,target=400000000000000n
const gate=t=>Number((BigInt(t)*target-1n)/unit+1n)
function hist(prefix,left,right,w=H){
  const bins=[]
  let peak=0,low=Infinity,count=0,first=null,qual=0
  const cut=gate(w)
  for(let i=left;i<=right;i++){
    const n=prefix[i]-prefix[i-w]
    bins[n]=(bins[n]||0)+1
    if(n>peak||first===null){peak=n;first=i}
    if(n>=cut)qual++
    if(n<low)low=n
    count++
  }
  const pct=p=>{
    let c=0
    for(let i=low;i<=peak;i++){c+=bins[i]||0;if(c*100>=p*count)return i}
  }
  return {first,packed:[low,Array.from({length:peak-low+1},(_,i)=>bins[low+i]||0)],
    summary:{count,high:peak,low,median:pct(50),p05:pct(5),p95:pct(95),at_target:qual}}
}
function longest(t,left,end,peak1h){
  // k successive receipts can fit in D= floor(k * unit / target) seconds
  // iff the last timestamp minus the first one is strictly less than D.
  const a=t.filter(n=>left<n&&n<=end)
  for(let k=a.length;k>0;k--){
    const d=Math.min(end-left,Number(BigInt(k)*unit/target))
    if(k>Math.ceil(d/3600)*peak1h)continue
    for(let i=0;i+k<=a.length;i++)if(a[i+k-1]-a[i]<d)return d
  }
  return 0
}
function band(s){
  const k=s.high,N=s.count
  function odds(h){
    const u=BigInt(h)*1000000000000n*BigInt(H),v=BigInt(k)*unit
    if(u<=v)return [BigInt(N),1n]
    const x=512n*u*unit
    return [BigInt(N)*x**256n,(x+(u-v)**2n)**256n]
  }
  let h=Number(BigInt(k)*unit/(BigInt(H)*1000000000000n))
  while(true){const [a,b]=odds(h);if(a*100n<=b)break;h++}
  let [a,b]=odds(400),d=0
  while(a*10n<=b){a*=10n;d++}
  return {observed_peak:k,windows:N,coverage_percent:99,per_day_ceil_TH:h,decimal_bound_at_400:d}
}
function merge(head,tail,end){
  const raw=z.gunzipSync(fs.readFileSync(head))
  A.equal(crypto.createHash('sha256').update(raw).digest('hex'),'15d0405e707cccbf8f7af4f9a3c702b4e6963fa8405b09d1f43303a57cc19bef')
  const a=JSON.parse(raw).parts, b=JSON.parse(z.gunzipSync(fs.readFileSync(tail)))
  A.equal(b.end,end);A.equal(b.schema,'local-numeric-121')
  const old=a.pop(),fresh=b.tail[0]
  A.equal(fresh.a,CHANGE)
  for(const k of ['events','reports'])A.deepEqual(fresh[k].slice(0,old[k].length),old[k])
  for(const item of b.tail){
    A(item.a>a.at(-1).z||item.a===CHANGE&&a.at(-1).z===CHANGE)
    A.equal(item.v,'v2.24.0')
    let prev=item.a,i=0,ok=0,inv=0
    for(const [t,x,y,n,q,rate] of item.reports){
      A(Number.isInteger(t)&&prev<t&&t-prev<=70&&t<=item.z&&Number.isInteger(x)&&x===y&&x>=i)
      A(rate===null||Number.isInteger(rate)&&rate>=0&&rate<=100000)
      while(i<y){
        const [s,c]=item.events[i]
        A(Number.isInteger(c)&&c>=0&&c<=3&&Number.isInteger(s)&&s<=t&&s>=prev)
        ok+=+(c===0);inv+=+(c===2)
        if(i>0)A(s>=item.events[i-1][0])
        i++
      }
      A.equal(ok,n);A.equal(inv,q)
      prev=t
    }
    a.push(item)
  }
  const last=a.at(-1),reports=last.reports
  A(reports.at(-2)[0]<=end&&end<reports.at(-1)[0]&&reports.at(-1)[0]===last.z)
  A.equal(reports.at(-1)[2],last.events.length)
  return a
}
function analyze(parts,end){
  const keys=['confirmed','accepted','all_replies','stale','invalid','error']
  const prefix=Object.fromEntries(keys.map(s=>[s,new Uint32Array(end+1)]))
  let times=[]
  for(const v of parts){
    let n=v.reports.at(-1)[3]
    for(const [t,k] of v.events){
      const accepted=k===0 && n-- > 0
      if(t<=0||t>end)continue
      if(k===0)prefix.accepted[t]++
      if(k<3)prefix.all_replies[t]++
      if(accepted){prefix.confirmed[t]++;times.push(t)}
      if(k)prefix[keys[k+2]][t]++
    }
  }
  for(let p of Object.values(prefix))for(let i=1;i<=end;i++)p[i]+=p[i-1]
  function interval(a,b){
    const v=keys.map(k=>prefix[k][b]-prefix[k][a])
    let s=0,d=0,total=0,r=null
    for(const item of parts){
      let last=null
      const span=(l,t)=>Math.max(0,Math.min(b,t)-Math.max(a,l))
      if(r!==null)d+=span(r,item.a)
      for(const line of item.reports){
        if(last!==null&&line[5]!==null){const w=span(last,line[0]);s+=w;total+=w*line[5]}
        last=line[0]
      }
      r=item.z
    }
    return [b-a,v[1],v[0],v[3],v[4],d,b-a-s-d,s,total,v[5]]
  }
  const summary={},distributions={},spans={},intervals={}
  for(const [k,start] of Object.entries({all:H,continued:OLD+1,local:LOCAL+H,resumed:START+H})){
    summary[k]={};distributions[k]={}
    for(const tag of keys.slice(0,3)){
      const h=hist(prefix[tag],start,end)
      summary[k][tag]=h.summary;distributions[k][tag]=h.packed
    }
  }
  for(const [name,a] of [['all',0],['resumed',START]]){
    const p=prefix.confirmed,durations=[1800,2139,2140,3600,21600,43200,64800,H]
    const rows=durations.map(w=>{const v=hist(p,a+w,end,w).summary;return [w,gate(w),v.count,v.at_target,v.high]})
    const d=longest(times,a,end,rows[3][4])
    const h=hist(p,a+d,end,d),t=h.first
    let report=null
    for(const part of parts)for(const row of part.reports)
      if(row[0]>t-d&&row[0]<=t&&row[5]!=null)report=Math.max(report||0,row[5])
    spans[name]={seconds:end-a,credits:p[end]-p[a],longest:d,rows,witness:{
      seconds:d,peak:h.summary.high,windows:h.summary.at_target,row:interval(t-d,t).slice(0,9),report_tenths:report}}
  }
  const pieces={test_day:[563865,563865+H],new_version:[CHANGE,CHANGE+H],
    whole:[0,end],resumed:[START,end],recent:[end-H,end]}
  for(let i=1;START+i*H<=end;i++)pieces['d'+i]=[START+(i-1)*H,START+i*H]
  for(const [k,p] of Object.entries(pieces))intervals[k]=interval(...p)
  return {schema:'rolling-121',whole_seconds:end,spans,intervals,hist:distributions,summary,
     benchmark:{TH:400,day:gate(H),unit:String(unit)},conditional:band(summary.all.all_replies),pool_settlement:null}
}
function check(x,end=DAY3){
  A.equal(x.whole_seconds,end);A.equal(x.schema,'rolling-121')
  A.deepEqual(x.benchmark,{TH:400,day:3837,unit:String(unit)})
  A.equal(x.pool_settlement,null)
  A.deepEqual(x.conditional,band(x.summary.all.all_replies))
  for(const [k,start] of Object.entries({all:H,continued:OLD+1,local:LOCAL+H,resumed:START+H})){
    for(const n of ['confirmed','accepted','all_replies']){
      const [a,b]=x.hist[k][n],d=x.summary[k][n]
      A.equal(a,d.low);A.equal(a+b.length-1,d.high)
      A(b.every(t=>Number.isSafeInteger(t)&&t>=0));A(b[0]>0&&b.at(-1)>0)
      A.equal(b.reduce((x,y)=>x+y),d.count);A.equal(d.count,end-start+1)
      A.equal(b.slice(Math.max(0,gate(H)-a)).reduce((x,y)=>x+y,0),d.at_target)
      for(const [key,p] of [['p05',5],['median',50],['p95',95]]){
        let sum=0
        A.equal(d[key],a+b.findIndex(t=>100*(sum+=t)>=p*d.count))
      }
    }
  }
  if(end===DAY3){
    const days=[x.intervals.d1,x.intervals.d2,x.intervals.d3]
    A.deepEqual(days[2],x.intervals.recent)
    A.deepEqual(x.intervals.resumed,days[0].map((n,i)=>n+days[1][i]+days[2][i]))
  }
}
if(require.main===module){
  const args=process.argv.slice(2),x=JSON.parse(fs.readFileSync(path.join(__dirname,'history121.json')))
  check(x)
  if(args.length){
    A.equal(args.length,3);A.equal(args[0],'--records')
    A.deepEqual(analyze(merge(args[1],args[2],DAY3),DAY3),x)
  }
  console.log('R121 independent rolling windows',x.summary.all.confirmed.count,x.summary.all.confirmed.at_target)
}
module.exports={analyze,check,longest,hist,merge,band}
