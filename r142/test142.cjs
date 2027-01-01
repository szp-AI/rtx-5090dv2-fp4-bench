'use strict'
const fs=require('node:fs'),ok=require('node:assert/strict'),path=require('node:path')
const {root,check,tags,verify,summarize}=require('./check142.cjs')
const graph=require(path.join(root,'r137/check137.cjs'))
const lines=fs.readFileSync(0,'utf8').trim().split(/\r?\n/).map(JSON.parse)
ok.equal(lines.length,4)
const tally=[0,0,0,0],end=lines.pop()
let used=0,other=0
function redistributed(rows,i,t,peers){
 const a=rows.map(row=>[...row])
 let need=t-a[i][4]
 ok(need>0)
 a[i][4]=t
 for(const j of peers.toReversed()){
  if(j===i)continue
  const d=Math.min(a[j][4]-a[j][3],need)
  a[j][4]-=d
  need-=d
 }
 ok.equal(need,0)
 const sum=c=>peers.reduce((s,j)=>s+BigInt(c[j][4]),0n)
 ok.equal(sum(rows),sum(a))
 return a
}
for(const b of lines){
 used+=check(b,'synthetic')
 const prev=b.prior.legacy
 for(const r of b.records){
  const k=r.stage,labels=tags(k),rows=r.counts
  for(const [j,t] of labels.entries()){
   const [e,a]=rows[j],cap=r.summary[t].warps
   const group=labels.flatMap((s,i)=>s===t?[i]:[])
   const trials=[[48*e,/hardware/],[cap*e,/per-kernel/],[cap*a,/active-cycle/]]
   for(const [n,[limit,regex]] of trials.entries()){
     if(n===1&&cap===48)continue
     const bad=redistributed(rows,j,limit+1,group)
     if(n===0&&k===137){
       const d={...prev,counts:Array.from({length:12},(_,i)=>bad.slice(i*16,i*16+16))}
       ok.deepEqual(graph.counts(d),prev.computed.totals)
       tally[3]++
     }
     ok.throws(()=>summarize(k,r.blocks,bad),regex)
     tally[n]++
   }
  }
  for(const x of [true,NaN,0,0.1,2**53]){
   const cs=rows.map(a=>[...a])
   cs[0][4]=x
   ok.throws(()=>verify({...r,counts:cs}));other++
  }
  for(const mutated of [{blocks:{}},{events:[]},{counts:rows.slice(1)},{summary:{}},{source:null,extra:true}]){
   ok.throws(()=>verify({...r,...mutated}))
   other++
  }
 }
}
ok.deepEqual(end,['synthetic',tally])
ok.deepEqual(tally,[960,912,960,192])
ok.equal(used,960);ok.equal(other,60)
console.log('Synthetic challenges',JSON.stringify(tally),'plus',other,'format checks. No measurement')
