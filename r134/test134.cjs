// Every row and every assignment is edited separately. No raw device samples.
'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs')
const {id,check,stage}=require('./check134.cjs')
const data=JSON.parse(fs.readFileSync(0,'utf8'))
assert.equal(data.kind,'CPU regression')
assert.equal(data.offset_pairs,96)
assert.equal(data.rejected,89)
assert.deepEqual(data.exits.map(pair=>pair[0].records.length),[3,6,7,7])
for(const [d,results] of data.exits)assert.deepEqual(check(d),results)
const d=data.exits.at(-1)[0]
let edits=0,late=0
for(const [j,v] of d.records.entries()) {
  if(!v.vectors)continue
  for(const r of v.vectors) {
    const event=r[4]
    const last=Math.floor((1000*r[2]+2000000)/999)
    assert.ok(last+1<1200000000)
    r[4]=last+1
    assert.throws(()=>stage(v,j),{code:'ERR_ASSERTION'})
    r[4]=event; edits++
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
assert.equal(late,3168)
const first=structuredClone(data.exits[0][0])
const q=first.records[2]
const x=q.vectors[30], y=q.vectors[30+49]
assert.deepEqual([x[2],x[4],y[2],y[4]],[30508311,30500111,30508311,30500111])
x[4]+=100000;y[4]-=100000
first.timing_digest=id(first.records)
assert.throws(()=>check(first),{code:'ERR_ASSERTION'})
q.event_excess=1
first.timing_digest=id(first.records)
assert.throws(()=>check(first),{code:'ERR_ASSERTION'})
q.usable=false
first.timing_digest=id(first.records)
assert.equal(check(first)[0].by_phase.plain,1)
console.log('CPU only. Matched four paths. Rejected',edits,'edited events and',late,'early choices, plus two edits with new digests.')
