'use strict'
const fs=require('node:fs'),z=require('node:zlib'),a=require('node:assert/strict')
const clock=require('./inside146.cjs'),base=require(clock.root+'/r144/check144.cjs'),session=require('./check146.cjs')
const [scope,key,list]=JSON.parse(fs.readFileSync(0,'utf8'))
a.equal(key,session.policy());a.equal(scope,'synthetic only')
a.deepEqual(list.map(x=>x[0]),['a60','a69','xv32O3'])
let checks=0
for(const [name,raw,bounds,slack,n] of list){
 const d=JSON.parse(z.gunzipSync(Buffer.from(raw,'base64')))
 const before=base.replay(d)
 a(!before.score.eligible);a.deepEqual(before.score.common,[5,6,7,8])
 a.deepEqual(clock.verify(d.rows),bounds)
 a.equal(n,610)
 for(const row of d.rows){
    const room=Math.min(...clock.margins(row).slice(1))
    const extra=Math.floor(room/1000)
    const tx=row.submit_ns+extra
    const item={...row,submit_ns:tx,inside_ns:row.end_ns-tx,submitted_ns:Math.max(row.submitted_ns,tx+2)}
    a(item.begin_ns<tx&&tx<item.submitted_ns&&item.submitted_ns<item.end_ns)
    a(Math.min(...clock.margins(item).slice(1))>=0)
    item.submit_ns++;item.inside_ns--
    a(Math.min(...clock.margins(item).slice(1))<0)
    checks++
 }
 const p=d.rows[132]
 a.equal(p.tag,'P/'+name)
 p.submit_ns+=800000;p.inside_ns-=800000
 const after=base.replay(d)
 a(after.score.eligible);a.deepEqual(after.score.common,[3,5,6,7,8])
 a.deepEqual(clock.margins(p),slack);a(slack[0]>0&&Math.min(...slack)<0)
 a.throws(()=>clock.verify(d.rows))
}
a.equal(checks,1830)
console.log('Three artificial score reversals rejected. Matched one-ns boundaries',checks,'deficit ps',-Math.min(...list[0][3]))
