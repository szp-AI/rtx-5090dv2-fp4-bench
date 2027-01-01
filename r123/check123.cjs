'use strict'
// Derive source strip identities with integer congruences and a separate index enumeration.
const fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto')
const check=require('node:assert/strict')
const list=(n,f)=>Array.from({length:n},(_,i)=>f(i))
const hash=b=>crypto.createHash('sha256').update(b).digest('hex')
const input=fs.readFileSync(path.join(__dirname,'cases123.json'))
check.equal(hash(input),'4b7b7f5a1483b2e67f6f667fbe220ad981a5245abd21bfda62fac25c985d4b13')
const book=JSON.parse(input)
check.equal(book.hardware,false)
check.equal(book.intervals,13950)
check.equal(book.starts,360)
const q={1:[0,25,20,3,28,23,15,10,5,18,13,8],3:[0,8,3,14,29,7,16,25,20,28,13,22],
         6:[0,3,6,9,12,15,13,16,19,22,25,28]}
const keys=[0,13,9,18,1,27,6,2,15,24,20,3,29,8,21,17,26,22,5,14,10,23,19,28,11,7,16,12,25,4]
check.deepEqual(keys.map(k=>7*k%30),book.offsets)
check.deepEqual(book.phase,{...q,3:[0,16,3,22,8,27,14,0,19,6,25,12]})
function table(m,r,j) {
  const z=list(m,k=>(j+7*r+Math.trunc(30*k/m))%30)
  const inv=list(30,x=>x).filter(g=>(g-j-7*r)*m%30===0)
  if(m)check.deepStrictEqual(z.slice().sort((a,b)=>a-b),inv)
  return z
}
function tally(seq,m,c) {
  const n=seq.length/c,counts=[],gaps=[]
  let no=0
  for(let slot=0;slot<c;slot++) {
    for(let g=0;g<30;g++) {
      const hit=[]
      for(let k=0;k<n;k++) {
        const z=seq[k*c+slot]
        if((g-7*z)*m%30===0)hit.push(k)
      }
      counts.push(hit.length)
      if(!hit.length)no+=30
      else {
        let prev=hit.at(-1)-n
        for(let t of hit){gaps.push(t-prev);prev=t}
      }
    }
  }
  return {min_hits:Math.min(...counts),max_hits:Math.max(...counts),lo:Math.min(...gaps),hi:Math.max(...gaps),missing:no}
}
function inspect(seq,m) {
  const short=[]
  for(let i=0;i<seq.length;i++){
    const touched=new Set()
    for(let k=0;k<6;k++)for(const g of table(m,seq[(i+k)%seq.length],i%30))touched.add(g)
    short.push(touched.size)
  }
  return {jobs:seq.length,strip:[1,6,12].map(c=>tally(seq,m,c)),
    ordinal:[1,6,12].map(c=>tally(seq,1,c)),six:[Math.min(...short),Math.max(...short)],
    first180:tally(seq.slice(0,180),m,6).missing}
}
function burst(seq,m){
  // For a fixed boundary j, all offsets are a translation by j. An unseen interval of
  // length k must fit in one circular hole. There are 31-k choices of its first boundary.
  const rows=list(seq.length,i=>{
    const offsets=new Set()
    for(let t=0;t<6;t++){
      for(let g=0;g<30;g++)if((g-7*seq[(i+t)%seq.length])*m%30===0)offsets.add(g)
    }
    const a=[...offsets].sort((u,v)=>u-v)
    a.push(30+a[0])
    const gaps=a.slice(1).map((v,j)=>v-a[j])
    check.equal(gaps.reduce((t,x)=>t+x,0),30)
    return list(30,j=>(30-j)*(30-gaps.reduce((t,x)=>t+Math.max(0,x-j-1),0)))
  })
  const counts=rows.map(x=>x.reduce((a,b)=>a+b,0)),lo=Math.min(...counts),hi=Math.max(...counts)
  const by_length=[Math.min,Math.max,(...x)=>x.reduce((a,b)=>a+b,0)].map(f=>list(30,j=>f(...rows.map(row=>row[j]))))
  return {lo,hi,total:counts.reduce((a,b)=>a+b,0),first:counts.indexOf(lo),counts,by_length,
    digest:hash(JSON.stringify(rows))}
}
let total=0
for (const m of [0,1,3,6]){
  const plan=book.modes[m].plan
  const calls=list(180,u=>[Math.floor(u/30),u%30,list(30,j=>table(m,u%30,j))])
  const bytes=60*16384+m*510*8192*4
  check.deepStrictEqual(plan,{bindings:180,bytes,copies:30*(2+m),reads:180*30*(2+m),
      body:180*30*m,guards:180*60,digest:hash(JSON.stringify(calls))})
  total+=plan.reads
  const entry=book.modes[m],baseline=list(360,i=>i%30)
  if(!m){check.deepEqual(entry.cycle,baseline);continue}
  const previous=list(360,i=>(q[m][i%12]+Math.floor(i/12))%30)
  const selected=list(360,i=>{
    const r=(book.phase[m][i%12]+Math.floor(i/12))%30
    return m===1?keys[r]:r
  })
  check.deepEqual(entry.cycle,selected)
  check.equal(new Set(selected.map((x,i)=>30*(i%12)+x)).size,360)
  for(let [name,v] of Object.entries({baseline,previous,selected})){
    check.deepEqual({agenda:inspect(v,m),bursts:burst(v,m)},entry[name])
  }
  const old=entry.baseline.bursts,now=entry.selected.bursts
  check.equal(old.lo,({1:11815,3:13503,6:13950})[m])
  check.equal(old.hi,old.lo)
  check.equal(now.lo,({1:12027,3:13503,6:13950})[m])
  check.ok(now.by_length[0].every((v,j)=>v>=old.by_length[1][j]))
  const z=entry.selected.agenda
  check.equal(z.first180,0)
  check.deepEqual(z.six,[Math.min(30,m*6),Math.min(30,m*6)])
  check.deepEqual(z.strip.map(v=>v.hi),({1:[33,31,30],3:[13,13,10],6:[5,5,5]})[m])
  for(const f of ['strip','ordinal'])for(let i=0;i<3;i++){
    check.equal(z[f][i].missing,0)
    check.ok(z[f][i].hi<=entry.previous.agenda[f][i].hi)
    check.equal(z[f][i].min_hits,z[f][i].max_hits)
  }
}
check.equal(total,book.commands)
console.log("All 30 lengths at 360 starts, three nonzero widths and three policies passed.",total,"transfers")
