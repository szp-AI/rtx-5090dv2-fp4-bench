// Recompute timing predicates directly from the R134 export, including non-scoring launches.
// No calls to Python, no inference of sensor integrity, device identity or promotion.
'use strict'
const assert=require('node:assert/strict'), fs=require('node:fs'), crypto=require('node:crypto'), path=require('node:path')
const digest=x=>crypto.createHash('sha256').update(x).digest('hex')
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':
  x&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x)
const id=x=>digest(canonical(x))
const order=[105,116,106,'basis','partial','trial',113]
const meta=[[1543,88],[535,56],[1854,18],[717,90],[24,8],[2232,18],[1080,18]]
const active=new Set([106,'trial',113])
const required='inputs_returned observed_end_ns pair polls rows stage'.split(' ')
const extended='bits draw_intervals event_excess gap_ns nomination ranges scoring submit_durations usable vectors'.split(' ')
const hex=h=>typeof h==='string'&&/^[0-9a-f]{64}$/.test(h)
// For e=floor(log2(ms)), one binary32 step is 1e6/2^(23-e) ns.
// Below 16 ms every positive integer in the domain is reachable.
// Above it the integer products here are less than 2^45, including ties.
function representable(t){
  if(!Number.isSafeInteger(t)||t<=0||t>=1200000000)return false
  if(t<16000000)return true
  let scale=524288
  for(let edge=32000000;t>=edge;edge*=2)scale/=2
  const r=(t*scale)%1000000
  const dist=2*Math.min(r,1000000-r)
  return dist<scale||dist===scale&&t%2===0
}
function nat(v,lo,hi) {assert.ok(Number.isSafeInteger(v)&&v>=lo&&v<=hi)}
function span(t,lo,hi) {
  assert.ok(Array.isArray(t)&&t.length===2)
  nat(t[0],lo+1,hi-1)
  nat(t[1],t[0],hi-1)
}
function stage(v,i) {
  const k=order[i],score=active.has(k)
  assert.equal(v.stage,k)
  assert.deepEqual(Object.keys(v).sort(),required.concat(score?extended:[]).sort())
  assert.deepEqual([v.rows,v.inputs_returned],meta[i])
  assert.ok(Array.isArray(v.pair)&&v.pair.length===2&&v.pair.every(hex))
  nat(v.polls,15,999999);nat(v.observed_end_ns,11900000001,119999999999)
  if(!score)return null
  const multi=k==='trial',n=k===106?10:8, prof=k===106?192:96,draws=multi?1728:k===106?864:576
  assert.equal(v.ranges,prof)
  assert.ok(Array.isArray(v.vectors)&&v.vectors.length===v.rows)
  assert.ok(Array.isArray(v.bits)&&v.bits.length===draws)
  assert.ok(Array.isArray(v.draw_intervals)&&v.draw_intervals.length===draws)
  if(multi){assert.equal(v.nomination,null);assert.equal(v.submit_durations,null)}
  else assert.ok(Array.isArray(v.submit_durations)&&v.submit_durations.length===v.rows)
  assert.ok(hex(v.scoring));assert.equal(typeof v.usable,'boolean')
  nat(v.gap_ns,1,120000000000)
  let total=0,d=0,end=11900000000
  const by_phase={layout:0,warm:0,plain:0,draw:0,profiled:0}
  for(const [j,a] of v.vectors.entries()) {
    assert.ok(Array.isArray(a)&&a.length===6)
    const [start,pre,wall,inside,event,post]=a
    nat(start,end+1,110999999999);nat(pre,1,120000000000);nat(wall,1,1399999999)
    nat(inside,1,wall);nat(event,1,1199999999);nat(post,1,120000000000)
    assert.ok(representable(event),'event cannot come from FP32 milliseconds')
    if(!multi)nat(v.submit_durations[j],1,inside)
    const getPhase=()=> {
      if(j<n)return 'layout'
      if(j<3*n)return 'warm'
      if(j>=v.rows-prof)return 'profiled'
      if(multi)return (j-24)%352<64?'plain':'draw'
      return j<v.rows-prof-draws?'plain':'draw'
    }
    const phase=getPhase()
    if(phase==='draw'){
      nat(v.bits[d],0,1);span(v.draw_intervals[d],end,start)
      if(!multi&&d===0)span(v.nomination,end,v.draw_intervals[0][0])
      d++
    }
    end=start+pre+wall+post
    assert.ok(end<v.observed_end_ns&&(multi||end<116000000000))
    // Largest event that still passes, computed by integer division.
    if(BigInt(event)>(1000n*BigInt(wall)+2000000n)/999n){total++;by_phase[phase]++}
  }
  assert.equal(d,draws)
  assert.equal(total,v.event_excess)
  assert.ok(!v.usable||total===0&&v.gap_ns<=1000000000)
  return {stage:k,checked:v.rows,draws,by_phase,total}
}
function programs() {
  const here=__dirname
  let root=path.dirname(here)
  if(!fs.existsSync(path.join(root,'r132')))root=path.join(root,'release')
  const read=(dir,name)=>digest(fs.readFileSync(path.join(dir,name)))
  const list=(dir,names)=>Object.fromEntries(names.split(' ').map(n=>[n,read(dir,n)]))
  const d=path.join(root,'r132')
  const seal=read(d,'SHA256SUMS')
  assert.equal(seal,'5f5fe3f0fd574d8fb8322d261bbd9ef96445e37f53a2ac68960f5ce7ce1066e2')
  return {seal,previous:list(d,'parents132.py timing132.py project132.py review132.py'),
    current:list(here,'base134.py events134.py export134.py')}
}
function check(d) {
  assert.deepEqual(Object.keys(d).sort(),['kind','programs','records','schema','timing_digest'])
  assert.equal(d.kind,'complete screen clocks')
  assert.equal(d.schema,134)
  assert.deepEqual(d.programs,programs())
  assert.ok(Array.isArray(d.records)&&[3,6,7].includes(d.records.length))
  assert.equal(id(d.records),d.timing_digest)
  return d.records.map(stage).filter(Boolean)
}
if(require.main===module){
  assert.equal(process.argv.length,3)
  const raw=fs.readFileSync(process.argv[2],'utf8'),d=JSON.parse(raw)
  assert.equal(canonical(d)+'\n',raw)
  console.log(canonical({clock_checks:check(d),scoring_checked:false}))
}
module.exports={id,check,stage,canonical,representable}
