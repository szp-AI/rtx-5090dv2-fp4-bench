'use strict'
// Verify simultaneous clocks and whole-batch scoring against the fixed input and selection plans.
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict'),z=require('node:zlib')
const home=path.dirname(__dirname),root=fs.existsSync(path.join(home,'r143'))?home:path.join(home,'release')
const read=(k,f)=>fs.readFileSync(path.join(root,'r'+k,f))
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex')
const q=JSON.parse(read(143,'plan143.json'))
const man=read(143,'SHA256SUMS')
a.equal(sha(man),'15912309d92ad375d3740ecfe2f1294d08f227c36562605b8cc19f514129e4b8')
for(const row of man.toString('ascii').trimEnd().split(/\r?\n/)){
 const [h,f]=row.split('  ');a.equal(path.basename(f),f);a.equal(sha(read(143,f)),h)
}
const cmp=require(path.join(root,'r143/check143.cjs')),timeline=require(path.join(root,'r143/timeline143.cjs'))
const m=require(path.join(root,'r140/check140.cjs')),power=require(path.join(root,'r64/power_interval.cjs'))
const {identity}=require(path.join(root,'r124/check124.cjs'))
const code=Object.fromEntries('base144 review144 load144 session144'.split(' ').map(t=>[t+'.py',sha(fs.readFileSync(path.join(__dirname,t+'.py')))]))
const keys=(d,n)=>a.deepEqual(Object.keys(d).sort(),n.split(' ').sort())
const seq=(s,n)=>a(Array.isArray(s)&&s.length===n)
const nat=(n,min=0,max=120000000000)=>a(Number.isSafeInteger(n)&&n>=min&&n<max)
const sum=x=>x.reduce((s,n)=>s+n,0)
const digest=x=>a(typeof x==='string'&&/^[0-9a-f]{64}$/.test(x))
function links(e){
 keys(e,'capacity links sha')
 digest(e.sha)
 a(e.links.length>=3&&e.links.length<=5)
 a.deepEqual(e.links.map(t=>t[0]),[97,96,83,'matched','drawn'].slice(0,e.links.length))
 for(const v of e.links){seq(v,3);digest(v[1]);digest(v[2])}
 a.deepEqual(Object.keys(e.capacity).sort(),Object.keys(q.arms).sort())
 for(const [name,n] of Object.entries(e.capacity)){
   const s=q.arms[name]
   nat(n,1,33);a(n*170>=s.grid&&n*s.nt<=1536&&n*s.nt*s.reg<=65536)
 }
}
function fields(v,order){
 keys(v,order.join(' '))
 return order.map(k=>{
  if(k!=='W')return v[k]
  const w=Math.round(v.W*1000)
  a(Math.abs(w-1000*v.W)<1e-5)
  return w
 })
}
function query(d){
 const r=identity(d.identity,d)
 const checks=[],h=d.paired_queries,retries=new Map(d.rechecks.map(v=>[v[0],v]))
 let cursor=0,prior=0,first_only=0,second_only=0,longest_ns=0,smallest_union=Infinity
 function inspect(i,b,e,expected){
    const [id,mask,t0,t1,t2,t3,x,y,n,bad]=h[cursor++]
    a(id===i&&bad===expected&&bad<=n&&n>=Math.max(x,y)&&n<=x+y)
    a(b<=t0&&t0<=t1&&t1<=t2&&t2<=t3&&t3<=e&&t3-t0<250000000)
    a((x||t2-t1>=90000000)&&(mask===3||prior===3)&&(!prior||prior&mask))
    prior=mask
    longest_ns=Math.max(longest_ns,t3-t0);smallest_union=Math.min(smallest_union,n)
    first_only+=Number(mask===1);second_only+=Number(mask===2)
 }
 for(const [i,b] of d.samples.entries()){
  checks.push([i,0],[i,1])
  if(b.retry_bad){
    checks.push([i,1],[i,0])
    const [,,n,x,y]=retries.get(i)
    inspect(i,x.census1_ns,x.power0_ns,n);inspect(i,x.power1_ns+88000000,y.census0_ns,0)
  }else inspect(i,b.start_ns,b.e0_ns,0)
 }
 a.deepEqual(checks,d.client_checks);a.equal(cursor,h.length)
 return {polls:{polls:cursor,first_only,second_only,longest_ns,smallest_union},board:r}
}
function measurements(d,excess){
 const rows=d.rows.map(x=>[x.include_start,x.begin_ns,x.end_ns,x.checked_ns,x.event_ns])
 const polls=d.samples.map(v=>fields(v,m.poll))
 const retries=d.rechecks.map(line=>{
   seq(line,5)
   const [i,delay,bad,x,y]=line
   return [i,delay,bad,fields(x,m.retry),fields(y,m.retry)]
 })
 nat(d.end_ns,11900000001)
 const samples=m.series({rows,polls,retries,end:d.end_ns}),l=samples.length
 const active={layout:0,warm:0,qualify:0,fixed:0,draw:0}
 const cp=d.checkpoints
 seq(cp,1235)
 let last=0,stamp=0,j=0
 for(const [i,v] of cp.entries()){
   seq(v,2)
   const [at,id]=v
   nat(at,Math.max(1,last))
   const forced=i<13||i>=1233,due=forced||at-stamp>=205000000
   a.equal(id,due?j:-1)
   last=at
   if(due){const z=samples[j++];a.equal(z.start_ns,at);last=z.sample_ns;stamp=at}
   if(!forced){
     const r=(i-13)>>1,p=(i-13)%2*2
     a(rows[r][p]<=at&&last<=rows[r][p+1])
     if(due)active[d.rows[r].phase]++
   }
 }
 a.equal(j,l);a(active.qualify&&active.fixed&&active.draw)
 let gap_ns=0,max_gap_ns=0
 for(let k=1;k<l;k++){
  max_gap_ns=Math.max(max_gap_ns,samples[k].start_ns-samples[k-1].start_ns)
  if(k>=13&&k<l-1)gap_ns=Math.max(gap_ns,samples[k].e1_ns-samples[k-1].e0_ns)
 }
 a(gap_ns>=Math.max(...d.rows.map(x=>x.wall_ns)))
 const begin=rows[30][0],end=rows.at(-1)[3]
 const energy=power.compare(samples,begin,end)
 const i0=samples.findLastIndex(v=>v.sample_ns<=begin),i1=samples.findIndex(v=>v.start_ns>=end)
 const x=samples[i0],y=samples[i1],bracket_W=(y.delta_mJ-x.delta_mJ)*2000000/(y.e1_ns+y.e0_ns-x.e1_ns-x.e0_ns)
 const pow=samples.concat(d.rechecks.map(r=>r[3])),peak=(items,k)=>Math.max(...items.map(v=>v[k]))
 const monitor={samples:l,checkpoints:cp.length,active,max_gap_ns,power_readings:pow.length,
  above_threshold:pow.filter(v=>v.W>400).length,peak_software:peak(pow,'W'),peak_temp:peak(pow,'C'),
  max_compute:peak(samples,'compute'),max_external:peak(samples,'external'),max_new_mixed:peak(samples,'new_mixed'),
  rechecks:retries.length,bracket:[i0,i1],bracket_W,power_certified:false}
 const valid=gap_ns<=1e9&&excess===0&&energy.consistent===true&&energy.enough_coverage===true
 return {valid,gap_ns,event_excess:excess,energy,...query(d),monitor}
}
function replay(d){
 keys(d,'version plan source witness device_capacity transfers rows draws decision identity samples checkpoints rechecks seen final_check after_release client_checks paired_queries end_ns complete')
 a.deepEqual([d.version,d.plan,d.source,d.seen,d.final_check,d.after_release,d.complete],
  [144,cmp.checkPlan(),code,true,true,true,true])
 links(d.witness);a.deepEqual(d.witness.capacity,d.device_capacity)
 a.deepEqual(d.transfers,{uploads:18,verified:36,batches:610,results:2440,words:2440*4177920,
            guard_fills:2440,body_fills:2440,returned:2440*16744448})
 seq(d.rows,610);seq(d.draws,288)
 let prev=11900000000,excess=0
 const data=[],bits=[],chosen=[]
 for(const [i,r] of d.rows.entries()){
  keys(r,'phase index tag bundle jobs slot guards rounds spans words errors boundaries include_start begin_ns submit_ns submitted_ns end_ns checked_ns event_ns wall_ns inside_ns')
  const line=[r.include_start,r.begin_ns,r.submit_ns,r.submitted_ns,r.end_ns,r.checked_ns]
  for(const x of line)nat(x,1,116000000000)
  a(line.every((v,j)=>v>(j?line[j-1]:prev))&&line[1]<111000000000)
  if(i>=322){
    const v=d.draws[i-322];seq(v,3)
    const [x,y,bit]=v;nat(x);nat(y)
    a(prev<x&&x<=y&&y<line[0])
    bits.push(bit)
  }
  prev=line[5]
  a.equal(r.wall_ns,line[4]-line[1]);a.equal(r.inside_ns,line[4]-line[2])
  a.equal(r.slot,i)
  a.deepEqual(r.guards,[0,1,2,3].map(j=>128+(4*i+j)%120))
  a.deepEqual(r.bundle,q.bundles[r.index]);a.deepEqual(r.jobs,q.packets[r.tag])
  a.deepEqual([r.rounds,r.words,r.errors,r.boundaries],[r.index?32768:1,4*4177920,0,true])
  const t=timeline.audit(r.tag,r.event_ns,r.spans)
  if(r.phase==='fixed'&&r.tag.startsWith('P/'))chosen.push([r.wall_ns,line[5]-line[0],...t])
  if(999*r.event_ns>1000*r.wall_ns+2000000)excess++
  data.push([r.phase,r.index,r.tag,r.wall_ns,r.inside_ns,r.event_ns])
 }
 const health=measurements(d,excess),score=cmp.check(data,bits,health.valid)
 a.equal(d.decision,score.candidate)
 seq(chosen,48)
 const [wall_ns,checked_ns,lo,hi]=[0,1,2,3].map(i=>sum(chosen.map(c=>c[i])))
 const fixed_dual={batches:48,wall_ns,checked_ns,envelope_bounds_ns:[lo,hi]}
 return {version:144,score,health,fixed_dual,words:d.transfers.words,duration_result:null}
}
if(require.main===module){
 a.equal(process.argv.length,4)
 const [here,before]=process.argv.slice(2)
 const b=fs.readFileSync(path.join(here,'dual144.json.gz'))
 const d=JSON.parse(z.gunzipSync(b))
 const prior=fs.readFileSync(path.join(before,'stages139.json'))
 a.equal(prior.at(-1),10);a.equal(sha(prior.subarray(0,-1)),d.witness.sha)
 const z0=JSON.parse(prior)
 a.equal(z0.selected_stage,null);a.equal(z0.selection,null)
 a.deepEqual(z0.records.map(x=>x.slice(0,3)),d.witness.links)
 for(const [k,x,y] of d.witness.links){
    const raw=fs.readFileSync(path.join(before,k+'.json.gz'))
    a.equal(sha(raw),x);a.equal(sha(fs.readFileSync(path.join(before,k+'.meta.json.gz'))),y)
    if(k===97||k===96){
      const caps=JSON.parse(z.gunzipSync(raw)).device_capacity
      for(const [label,n] of Object.entries(d.device_capacity))a.equal(n,caps[label])
    }
 }
 const out={...replay(d),raw:sha(b)}
 a.deepEqual(out,JSON.parse(fs.readFileSync(path.join(here,'summary144.json'))))
 console.log('Device record consistency',out.score.candidate,out.score.eligible,'No duration result')
}
module.exports={replay,measurements}
