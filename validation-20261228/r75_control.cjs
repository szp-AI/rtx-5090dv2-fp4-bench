'use strict'
// Independent sweep over sample intervals. Enumerate the distributions of each score by convolution.
const fs = require('node:fs'), path = require('node:path'), check = require('node:assert/strict')
const seq = n => Array.from({length:n},(_,i)=>i)
const sum = a => a.reduce((s,v)=>s+v,0)
const keys = ['event_ns','wall_ns','with_checks_ns','poll_ns','outside_poll_ns']
const comparisons = ['t2/u2','b2/s2','t4/u4','b4/s4','d2/p2','q0/aa']
const threshold = 127000000

function sweep(doc) {
 const M=doc.samples, C=doc.checkpoints, rows=doc.rows.slice(24).map((r,i)=>({
    ...r,id:i,poll_ns:0,outside_poll_ns:r.checked_ns-r.include_start
 }))
 check.deepEqual([C.length,M.length,doc.paired_queries.length,doc.rechecks.length,rows.length],[1215,312,317,5,576])
 const linked=C.filter(([t,k])=>k!==-1)
 check.deepEqual(linked,M.map((v,i)=>[v.start_ns,i]))
 let probes=0, j=0
 const retries=[]
 for(const [i,poll] of M.entries()){
    const t=poll.start_ns, u=poll.sample_ns
    check(t<=poll.e0_ns&&poll.e0_ns<=poll.e1_ns&&poll.e1_ns<=u)
    check(!i||t>M[i-1].sample_ns)
    let count=0
    for(const q of doc.paired_queries){
      if(q[0]!==i) continue
      check(t<=q[2]&&q[2]<=q[3]&&q[3]<=q[4]&&q[4]<=q[5]&&q[5]<=u)
      count++
    }
    const nested=doc.rechecks.find(thing=>thing[0]===i)
    check.equal(+!!nested,+!!poll.retry_bad)
    check.equal(count,nested?2:1)
    if(u<rows[0].include_start||t>rows.at(-1).checked_ns) continue
    while(j<rows.length&&rows[j].checked_ns<t) j++
    const v=rows[j]
    check(v&&v.end_ns<t&&u<v.checked_ns&&v.poll_ns===0)
    v.poll_ns=u-t
    v.outside_poll_ns-=u-t
    probes++
    if(nested){
        const [idx,delay,mask,initial,last]=nested
        check(mask===poll.retry_bad&&delay>0&&initial.census0_ns===t)
        check(initial.power1_ns+delay<=last.census0_ns&&last.power1_ns<=u)
        retries.push([v.id,v.tag,delay,u-t])
    }
 }
 check(probes===291&&retries.length===5)
 let entry=0
 for (const t of rows) {
    check.equal(t.side,Math.floor(t.id/144))
    check.equal(t.pos,t.id%144)
    check(t.phase==='measure'&&t.errors===0&&t.words===4*4177920&&t.count===4&&t.boundaries)
    check.equal(t.wall_ns,t.end_ns-t.begin_ns)
    check.equal(t.with_checks_ns,t.checked_ns-t.include_start)
    check(0<t.event_ns&&t.event_ns<=t.wall_ns&&t.outside_poll_ns>t.wall_ns)
    check.equal(t.event_ns>threshold,t.wall_ns>threshold)
    if(t.id>0) check(t.include_start>=rows[t.id-1].checked_ns)
    while(C[entry][0]<t.include_start) entry++
    const [v,k]=C[entry++], [s,n]=C[entry++]
    check(k===-1&&v<t.begin_ns&&t.end_ns<s&&s<t.checked_ns&&t.checked_ns<C[entry][0])
    check.equal(n!==-1,t.poll_ns!==0)
 }
 return {rows,retries}
}

function dist(choices) {
 let h=[1]
 for (const two of choices) {
   const nxt=Array(h.length+2).fill(0)
   for(const dx of two) for(let j=0;j<h.length;j++) nxt[j+dx]+=h[j]
   h=nxt
 }
 check.equal(sum(h),2**24)
 return [sum(choices.map(v=>v[0])),h.findIndex(x=>x!==0),h.findLastIndex(x=>x!==0)]
}
function byTime(a,b,field) {
 const groups=[]
 for(const side of seq(4)) for(const input of seq(6).map(k=>k+2)){
   const pick=rows=>rows.filter(t=>t.side===side&&t.index===input)
   const g=[pick(a),pick(b)]
   check(g.every(k=>k.length===2))
   check.deepEqual(...g.map(k=>k.map(t=>Math.floor(t.id/12))))
   groups.push(g.map(gr=>gr.map(t=>t[field])))
 }
 const scores=[(x,y)=>x<y,(x,y)=>x===y,(x,y)=>x>threshold&&y>threshold]
 const ranges=scores.map(test=>dist(groups.map(([x,y])=>
    [0,1].map(i=>Number(test(x[0],y[i]))+Number(test(x[1],y[1-i]))))))
 const remove=seq(24).map(skip=>[0,1].map(i=>sum(groups.filter((g,j)=>j!==skip).map(g=>sum(g[i])))))
 remove.sort((x,y)=>Number(BigInt(x[1])*BigInt(y[0])-BigInt(x[0])*BigInt(y[1])))
 return {direct:ranges.map(r=>r[0]),low:ranges.map(r=>r[1]),high:ranges.map(r=>r[2]),
   omit_low:remove[0],omit_high:remove.at(-1)}
}

function derive(source,report) {
 const {rows,retries}=sweep(source)
 check(source.complete&&source.after_release&&source.seen&&source.final_check)
 check(report.timing_eligible&&report.duration===null)
 const slowest=rows.reduce((t,v)=>t.wall_ns<v.wall_ns?v:t)
 const base=slowest.begin_ns
 const m=source.samples
 const sampleBefore=m.findLast(v=>v.sample_ns<base),sampleAfter=m.find(v=>v.start_ns>slowest.end_ns)
 const anomaly={index:slowest.id,side:slowest.side,input:slowest.index,
    controls:rows.filter(t=>['t2','u2'].includes(t.tag)&&t.side===slowest.side&&t.index===slowest.index)
     .map(t=>[t.id,t.tag,t.wall_ns,t.event_ns]),
    poll_offsets_ns:[sampleBefore.sample_ns-base,sampleAfter.start_ns-base]}
 const matches={}
 for(const name of comparisons){
    const parts=name.split('/').map(tag=>rows.filter(t=>t.tag===tag))
    const totals=parts.map(L=>{
      check.equal(L.length,48)
      const a=keys.map(k=>sum(L.map(t=>t[k])))
      const profile=report.scores[L[0].tag]
      check.equal(a[0],profile.event_ns.ns)
      check.equal(a[1],profile.wall_ns.ns)
      const n=L.filter(t=>t.wall_ns>threshold).length
      check.equal(n,profile.slow)
      return [...a,L.filter(t=>t.poll_ns>0).length,n]
    })
    matches[name]={totals,timings:{event_ns:byTime(...parts,'event_ns'),wall_ns:byTime(...parts,'wall_ns')}}
 }
 return {version:1,raw:report.source,review:'cce986b487deee053af3be0ae3570d2f026556a7efa3f11d431fb7506483021e',
         slow_ns:threshold, columns:[...keys,'polls','slow'],counts:['wins','ties','both_slow'],
         query_counts:[1215,312,317,5],case:anomaly,retries,matches}
}
function test(doc,report,reference) {
 const value=derive(doc,report)
 check.deepEqual(value,reference)
 let trials=0
 function reject(obj,key,newval){
    const old=obj[key]
    try {obj[key]=newval;check.throws(()=>check.deepEqual(derive(doc,report),reference));trials++}
    finally {obj[key]=old}
 }
 reject(doc.samples[37],'sample_ns',doc.rows[24+37].end_ns)
 reject(doc.samples[37],'start_ns',doc.rows[24+36].begin_ns)
 reject(doc.paired_queries[31],5,0)
 reject(doc.checkpoints.find(t=>t[1]===28),1,-1)
 reject(doc.rechecks[2],1,doc.rechecks[2][1]+1)
 reject(doc.rows[24+281],'errors',1)
 reject(doc.rows[24+286],'index',6)
 reject(doc.rows[24+151],'tag','u2')
 reject(doc.rows[24+152],'event_ns',129000000)
 reject(doc.rows[24+151],'with_checks_ns',0)
 reject(reference.matches['t2/u2'].timings.wall_ns.low,0,21)
 reject(reference.matches['q0/aa'].totals[1],3,0)
 reject(reference.case.poll_offsets_ns,0,-1)
 check.deepEqual(derive(doc,report),reference)
 return trials
}
if(require.main===module){
 const original=require('./schedule_effect.cjs').fromRelease(process.argv[2])
 const expected=JSON.parse(fs.readFileSync(path.join(__dirname,'r75_control.json')))
 console.log('R75 control, 576 batches, 291 enclosed samples, 6 comparisons. Rejected',test(...original,expected),'edits.')
}
module.exports={derive,sweep,dist,test}
