'use strict'
// Brute-force cross-products with integer comparisons for the two distinct time bases.
const fs=require('node:fs'),zlib=require('node:zlib'),crypto=require('node:crypto')
const assert=require('node:assert/strict'),path=require('node:path')
const tags=['q0','c8x64','p16t0321u32','xv32O3']
const t=2139095040n,op=t*32768n,goal=3352n
const aux=new Map([['sm__pipe_tensor_cycles_active.sum','P'],['sm__issue_active.sum','I'],
 ['smsp__warps_active.sum','W'],['smsp__warps_issue_stalled_short_scoreboard.sum','S'],
 ['smsp__warps_issue_stalled_math_pipe_throttle.sum','M']])
const hash='5097b6a87f9207c34cb76446c5610d157c88c1980c410434d5cdefd69fe5163c'
function read(file){
  const raw=fs.readFileSync(file)
  assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),hash)
  const p=JSON.parse(zlib.gunzipSync(raw))
  assert.deepEqual([p.plan,p.complete,p.after_release,p.groups.length,p.rows.length],
    ['7d5a08146a8692bf5a873068425215256bd2035235451a3fdcbaa67a0ba9a023',true,true,36,588])
  const all=[],plain=[]
  for(const [i,r] of p.rows.slice(12).entries()){
    const g=p.groups[Math.floor(i/16)]
    assert.ok(tags.includes(r.tag)&&r.boundaries&&r.words===4177920&&!r.errors&&r.slot===i%16)
    assert.equal(r.end_ns-r.begin_ns,r.wall_ns)
    if(!g){
      assert.equal(r.phase,'plain')
      plain.push(r)
      continue
    }
    assert.equal(r.phase,'profiled')
    const key='x'+String(r.slot).padStart(2,'0')+'_'+r.tag+'_'+r.index+'_'+r.slot
    assert.equal(g.planned[r.slot],key)
    assert.equal(g.event_ns[r.slot],r.event_ns)
    assert.deepEqual(g.metrics.slice(0,4),['sm__cycles_elapsed.sum','sm__cycles_active.sum',
      'sm__inst_executed_pipe_tensor.sum','smsp__warps_eligible.sum'])
    const mode=aux.get(g.metrics[4])
    const matching=g.raw.filter(x=>x.name===key)
    assert.ok(mode&&g.manual&&g.dropped===0&&g.passes===1&&matching.length===1)
    const numbers=matching[0].counters.slice(0,3)
    assert.ok(numbers.every(Number.isSafeInteger))
    const [e,a,x]=numbers.map(BigInt)
    assert.ok(x===t&&a>0&&a<=e)
    all.push({i,e,a,slot:i%16,implementation:r.tag,mode,input:r.index,event:BigInt(r.event_ns),wall:BigInt(r.wall_ns)})
  }
  assert.equal(all.length,480)
  assert.equal(plain.length,96)
  return {all,plain,plan:p.plan}
}
function brute(rows,k){
  // A row supplies cycles per time. A second row supplies useful work per active cycle.
  let x,y,num=0n,den=1n
  for(const r of rows){
    for(const s of rows){
      const ab=s.a*r[k]
      if(r.e*den>num*ab){x=s;y=r;num=r.e;den=ab}
    }
  }
  return [op*num,den*1000n,x,y]
}
function metric(rows,k){
  const [p,q,x,y]=brute(rows,k)
  let sum=0n,active=0n,time=0n,fast=rows[0],best=rows[0]
  for(const r of rows){
    sum+=r.e;active+=r.a;time+=r[k]
    if(fast[k]>r[k])fast=r
    if(r.e*best[k]*best.a>best.e*r[k]*r.a)best=r
  }
  const f=(x,y)=>Number(x)/Number(y),n=rows.length
  return {n,sum_elapsed:Number(sum),sum_active:Number(active),sum_duration:Number(time),
    measured:f(op*BigInt(n),1000n*time),active_share:f(active,sum),pooled_full:f(op*BigInt(n)*sum,time*1000n*active),
    fastest:f(op,fast[k]*1000n),same_full:f(op*best.e,best[k]*best.a*1000n),
    marginal_full:f(p,q),selected:[x,y,best].map(u=>({elapsed:Number(u.e),active:Number(u.a),duration:Number(u[k]),tops:f(op,1000n*u[k])})),witnesses:[x.i,y.i,best.i],max_ops_per_active:f(op,x.a),
    max_aggregate_cycles_ns:f(y.e,y[k]),needed_ops_per_active:f(goal*1000n*y[k],y.e),
    needed_factor:f(goal*q,p),reaches:p>=q*goal}
}
function report(p){
  const panels={}
  for(const k of ['event','wall']){
    const groups={},exclude_one={}
    for(const tag of tags)for(const m of aux.values()){
      const r=p.all.filter(x=>x.mode===m&&x.implementation===tag)
      assert.ok(r.length===24&&new Set(r.map(t=>t.input)).size===6)
      groups[tag+'/'+m]=metric(r,k)
    }
    for(const c of ['implementation','mode','input','slot']){
      exclude_one[c]={}
      for(const label of new Set(p.all.map(x=>x[c]))){
        const [a,b]=brute(p.all.filter(t=>t[c]!==label),k)
        exclude_one[c][label]=Number(a)/Number(b)
      }
    }
    const plain_tops=Number(op)*p.plain.length/(1000*p.plain.reduce((n,r)=>n+r[k+'_ns'],0))
    panels[k]={all:metric(p.all,k),groups,exclude_one,plain_tops}
  }
  return {version:1,plan:p.plan,source:hash,scope:'R65/observed-factors-only',panels,
      device_pass:null,hardware_bound:null}
}
function check(x,y){
  if(typeof x==='number'&&!Number.isInteger(x)){
    assert.ok(Number.isFinite(y)&&Math.abs(x-y)<=1e-12*Math.abs(x))
  }else if(x&&typeof x==='object'){
    assert.deepEqual(Object.keys(x).sort(),Object.keys(y).sort())
    for(const k in x)check(x[k],y[k])
  }else assert.deepEqual(x,y)
}
if(require.main===module){
  const p=read(process.argv[2]),r=report(p)
  if(!process.argv.includes('--preview'))check(r,JSON.parse(fs.readFileSync(path.join(__dirname,'cycle_budget.json'))))
  for(const [k,v] of Object.entries(r.panels)){
    const span=tag=>{const w=Object.values(v.groups).map(x=>x[tag]);return [Math.min(...w),Math.max(...w)]}
    console.log(k,JSON.stringify({all:v.all,pooled:span('pooled_full'),range:span('active_share'),
      witnesses:v.all.witnesses.map(i=>{let t=p.all.find(x=>x.i===i);return [t.implementation,t.input,t.mode,i%16]}),
      plain:v.plain_tops}))
  }
}
module.exports={read,metric,report,check}

