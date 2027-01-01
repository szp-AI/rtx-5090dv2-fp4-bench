// Every row and every assignment is edited separately. No raw device samples.
'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs')
const {id,check,stage,representable}=require('./check134.cjs')
const data=JSON.parse(fs.readFileSync(0,'utf8'))
assert.equal(data.kind,'CPU regression')
assert.equal(data.offset_pairs,96)
assert.equal(data.rejected,89)
assert.deepEqual(data.exits.map(pair=>pair[0].records.length),[3,6,7,7])
for(const [d,results] of data.exits)assert.deepEqual(check(d),results)
const d=data.exits.at(-1)[0]
let edits=0,late=0,unavailable=0
assert.equal(data.grid.length,14)
const crypto=require('node:crypto')
for(const [l,h,n,digest]of data.grid){
  const b=Buffer.alloc(h-l+1)
  for(let i=l;i<=h;i++)b[i-l]=Number(representable(i))
  assert.equal(b.length-b.reduce((v,k)=>v+k,0),n)
  assert.equal(crypto.createHash('sha256').update(b).digest('hex'),digest)
}
assert.deepEqual(data.grid[0].slice(0,3),[30500000,30540740,19381])
for(const v of [true,0,-1,1.5,'5',null,1200000000])assert.equal(representable(v),false)
for(const [j,v] of d.records.entries()) {
  if(!v.vectors)continue
  for(const r of v.vectors) {
    const event=r[4]
    const last=Math.floor((1000*r[2]+2000000)/999)
    assert.ok(last+1<1200000000)
    r[4]=last+1
    while(!representable(r[4])&&r[4]<last+160)r[4]++
    assert.ok(representable(r[4]))
    assert.throws(()=>stage(v,j),{code:'ERR_ASSERTION'})
    r[4]=event+1
    while(representable(r[4])&&r[4]<event+8)r[4]++
    assert.ok(!representable(r[4])&&r[4]<=last)
    assert.throws(()=>stage(v,j),/event cannot come from FP32 milliseconds/)
    unavailable++;r[4]=event; edits++
  }
  for(const gap of v.draw_intervals) {
    const start=gap[0]
    gap[0]=0
    assert.throws(()=>stage(v,j),{code:'ERR_ASSERTION'})
    gap[0]=start;late++
  }
  stage(v,j)
}
assert.equal(edits,5166)
assert.equal(unavailable,5166)
console.log('FP32 clock grid',data.grid.reduce((n,[l,h])=>n+h-l+1,0),'single edits',unavailable)
assert.equal(late,3168)
const first=structuredClone(data.exits[0][0])
const q=first.records[2]
const x=q.vectors[30], y=q.vectors[30+49]
assert.deepEqual([x[2],x[4],y[2],y[4]],[30508311,30500111,30508311,30500111])
x[4]+=100006;y[4]-=100006
assert.ok(representable(x[4])&&representable(y[4]))
first.timing_digest=id(first.records)
assert.throws(()=>check(first),{code:'ERR_ASSERTION'})
q.event_excess=1
first.timing_digest=id(first.records)
assert.throws(()=>check(first),{code:'ERR_ASSERTION'})
q.usable=false
first.timing_digest=id(first.records)
assert.equal(check(first)[0].by_phase.plain,1)
console.log('CPU only. Matched four paths. Rejected',edits,'edited events and',late,'early choices, plus two edits with new digests.')
