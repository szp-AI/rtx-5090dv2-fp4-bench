'use strict'
// CPU costs only. Independent grouping at each call boundary and verification
// of the aggregate inequalities, even when private inputs are unavailable.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const root=fs.existsSync(path.join(__dirname,'rot_order.cjs'))?__dirname:path.join(__dirname,'../public')
const {possible,schedule,digest}=require(path.join(root,'rot_order.cjs'))
const args=process.argv.slice(2)
a(args.length===0||args.length===2)
const [base=__dirname,raw]=args
const bytes=(dir,name)=>fs.readFileSync(path.join(dir,name))
const obj=(d,n)=>JSON.parse(bytes(d,n))
const doc=obj(__dirname,'rot_cost.json'),budget=obj(__dirname,'rot_budget.json')
const manifest={schema:'rotation-host-only-1',operation:'rot_copy.init',gpu_measurement:null,
  dispatch:digest(bytes(base,'rot_dispatch.py')),trial:digest(bytes(base,'rot_trial.json')),
  budget:digest(bytes(__dirname,'rot_budget.json')),modes:{}}
a(budget.simulation&&budget.reserve_ns===3e9)
let total=0
for(const mode of ['six','mosaic']){
 const tags=possible(mode)
 const model=digest(bytes(base,'rot_memory_'+mode+'.json'))
 const plans=budget.plans[mode]
 a.equal(Object.keys(plans).length,4)
 const minimum=Math.floor(Math.min(...Object.values(plans).map(pair=>{
    a.equal(pair[1].candidate_extra_ns,4e6)
    return pair[1].ns_per_return[0]
 }))/1000)
 const r=doc.modes[mode],vals=[],upper=[],steps=schedule(mode)
 const spans=[[0,steps.length-1],[0,steps.length]]
 for(let i=0;i<steps.length;i+=512)spans.push([i,Math.min(steps.length,i+512)])
 const count=tags.length*steps.reduce((n,r)=>n+r[4],0)
 a.equal(count,mode==='six'?32304:65568)
 total+=count
 let stats
 if(raw){
   const info=bytes(raw,'cost-'+mode+'.json'),series=JSON.parse(info)
   const data=series.durations_ns
   a.deepEqual(series,{schema:'rot-cpu-cost-1',timed:'rot_copy.init',mode,model,
       code:manifest.dispatch,trial:manifest.trial,durations_ns:data})
   a.deepEqual(Object.keys(data).sort(),[...tags].sort())
   for(const k of tags){
      const seq=schedule(mode,k),x=data[k],sums=[]
      let j=0
      for(const row of seq){
        const b=x.slice(j,j+row[4])
        a.equal(b.length,row[4])
        for(const v of b)a(Number.isSafeInteger(v)&&v>0&&v<1e9)
        sums.push(b.reduce((p,v)=>p+v,0));j+=row[4]
        vals.push(...b)
      }
      a.equal(j,x.length)
      for(const [i,[l,h]] of spans.entries()){
         const elapsed=sums.slice(l,h).reduce((p,v)=>p+v,0)
         const n=seq.slice(l,h).reduce((s,row)=>s+row[4],0)
         upper[i]=Math.max(upper[i]||0,Math.ceil(elapsed/(n*1000)))
      }
   }
   vals.sort((a,b)=>a-b)
   a.equal(vals.length,count)
   const elapsed=vals.reduce((p,v)=>p+v,0)
   stats={durations_sha256:digest(info),max_mean_per_span_ceil_us:upper,
           sum_ceil_ms:Math.ceil(elapsed/1e6),mean_ceil_us:Math.ceil(elapsed/(1000*count)),
           over_1_2_3_4_ms:[1,2,3,4].map(i=>vals.filter(x=>x>i*1e6).length),
           p50_p95_p99_max_ceil_us:[50,95,99,100].map(p=>Math.ceil(vals[Math.ceil(count*p/100)-1]/1000))}
 }else{
   const {durations_sha256,max_mean_per_span_ceil_us,sum_ceil_ms,mean_ceil_us,over_1_2_3_4_ms,p50_p95_p99_max_ceil_us}=r
   stats={durations_sha256,max_mean_per_span_ceil_us,sum_ceil_ms,mean_ceil_us,over_1_2_3_4_ms,p50_p95_p99_max_ceil_us}
 }
 const u=stats.max_mean_per_span_ceil_us
 a.equal(u.length,spans.length)
 a(/^[0-9a-f]{64}$/.test(stats.durations_sha256))
 const q=stats.p50_p95_p99_max_ceil_us,z=stats.over_1_2_3_4_ms
 a.equal(q.length,4);a.equal(z.length,4)
 a(q.every((v,i)=>Number.isInteger(v)&&v>0&&(!i||q[i-1]<=v)))
 a(z.every((v,i)=>Number.isInteger(v)&&v>=0&&v<=count&&(!i||z[i-1]>=v)))
 a(u.every(v=>Number.isInteger(v)&&v>0&&v<=q[3]))
 a(Number.isInteger(stats.mean_ceil_us)&&stats.mean_ceil_us>0&&stats.mean_ceil_us<=u[1])
 a(Number.isInteger(stats.sum_ceil_ms)&&stats.sum_ceil_ms>0)
 a((stats.sum_ceil_ms-1)*1000<count*stats.mean_ceil_us&&stats.sum_ceil_ms*1000>count*(stats.mean_ceil_us-1))
 manifest.modes[mode]={...stats,model,candidates:tags.length,returns:count,
    bytes:count*(510*128*64*4+32768),budget_floor_us:minimum,stress_slack_floor_us:minimum-Math.max(...u)}
}
a.deepEqual(doc,manifest)
console.log('CPU only',raw?'replayed private durations':'checked aggregate bounds',total)
