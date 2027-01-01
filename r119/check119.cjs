'use strict'
// Derive source strip identities with integer congruences and a separate index enumeration.
const fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto')
const check=require('node:assert/strict')
const list=(n,f)=>Array.from({length:n},(_,i)=>f(i))
const hash=b=>crypto.createHash('sha256').update(b).digest('hex')
const input=fs.readFileSync(path.join(__dirname,'map119.json'))
check.equal(hash(input),'26643725ed0d705de39f67cbb623e2d3f6761ed85133020871bdff7434347157')
const book=JSON.parse(input)
check.equal(book.device,false)
check.equal(book.performance,null)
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
let total=0
for (const m of [0,1,3,6]){
  const plan=book.folds[m].plan
  const calls=list(180,u=>[Math.floor(u/30),u%30,list(30,j=>table(m,u%30,j))])
  const bytes=60*16384+m*510*8192*4
  check.deepStrictEqual(plan,{bindings:180,bytes,copies:30*(2+m),reads:180*30*(2+m),
      body:180*30*m,guards:180*60,digest:hash(JSON.stringify(calls))})
  total+=plan.reads
  if(!m)continue
  const t=book.phase[m],steps=[0,7,0,1,0,0,0]
  check.equal(t.length,12)
  const seq=[]
  for(let block=0;block<150;block++)for(let r of t)seq.push((block+r)%30)
  const refs={fixed:list(1800,i=>i%30),block:list(1800,i=>(i+steps[m]*Math.floor(i/30))%30),balanced:seq}
  check.deepStrictEqual(seq.slice(0,360),book.folds[m].cycle)
  check.equal(new Set(seq.slice(0,360).map((r,i)=>(i%12)*30+r)).size,360)
  for(const [name,a] of Object.entries(refs))
    check.deepStrictEqual(inspect(a,m),book.folds[m].cases[name])
  const z=book.folds[m].cases.balanced
  check.equal(z.first180,0)
  check.deepStrictEqual(z.six,[Math.min(30,m*6),Math.min(30,m*6)])
  check.deepStrictEqual(z.strip.map(v=>v.hi),({1:[33,31,30],3:[13,13,10],6:[5,5,5]})[m])
  check.deepStrictEqual(z.strip.map(x=>x.missing),[0,0,0])
  check.equal(z.ordinal[2].missing,0)
}
console.log('Independent verification of',total,'planned transfers, 3 policies, all slot and marker states.')
