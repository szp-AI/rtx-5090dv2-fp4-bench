// Independent arithmetic for the balanced panels, using pre-projection time edges.
'use strict'
const fs=require('node:fs')
const assert=require('node:assert/strict')
const ops=65536*510*4*16*32768
const words=510*128*64
const goal=3352
const budget=Number(BigInt(ops)*48n/(1000n*BigInt(goal)))
function ratioSet(x,b) {
  const variants=[[],[],[]]
  for(let mask=0;mask<64;mask++) {
    const keep=[0,1,2,3,4,5].filter(j=>mask&(1<<j))
    if(keep.length<4)continue
    function slow(rows) {
      return Math.max(...[0,1,2].map(i=>keep.reduce((n,j)=>n+rows[j][i],0)))
    }
    variants[6-keep.length].push([slow(b),slow(x),keep.map(i=>i+3)])
  }
  function ids(a,b) {
    for(let j=0;j<a[2].length;j++) if(a[2][j]!==b[2][j])return a[2][j]-b[2][j]
    return 0
  }
  function compare(a,b) {
    return Math.sign(Number(BigInt(a[0])*BigInt(b[1])-BigInt(a[1])*BigInt(b[0])))
  }
  return variants.map((v,omitted)=>({omitted,tested:v.length,
    low:v.toSorted((a,b)=>compare(a,b)||ids(a,b))[0],
    high:v.toSorted((a,b)=>compare(b,a)||ids(a,b))[0]}))
}
function recompute(rows) {
  const labels=[...new Set(rows.map(r=>r[2]))].sort()
  assert.equal(labels.length,8)
  const data={}
  for(const t of labels) {
    const r=rows.filter(v=>v[2]===t)
    assert.equal(r.length,48)
    const ns=r.map(([i,s,k,a,b,c,d,e,z])=>[d-b,d-c,z,b-a,e-d,e-a])
    const sums=Array(6).fill(0)
    const inputs=Array.from({length:6},()=>[0,0,0])
    const counts=Array(6).fill(0)
    for(let j=0;j<48;j++) {
      const idx=r[j][0]-3
      counts[idx]++
      ns[j].forEach((v,l)=>{
        sums[l]+=v
        if(l<3)inputs[idx][l]+=v
      })
    }
    assert.deepEqual(counts,Array(6).fill(8))
    const clocks_ns=sums.slice(0,3)
    const largest_total_ns=Math.max(...clocks_ns)
    data[t]={jobs:48,words:words*48,logical_operations:ops*48,clocks_ns,per_input_ns:inputs,largest_total_ns,
      setup_ns:sums[3],tail_ns:sums[4],observed_ns:sums[5],budget_ns:budget,excess_ns:largest_total_ns-budget}
  }
  for(const t of labels)data[t].compared_with_q0=ratioSet(data[t].per_input_ns,data.q0.per_input_ns)
  return data
}
function panels(k,r) {
  if(k!==106)return [recompute(r)]
  const blocks=[[],[]]
  // Only the first design has c16. Classify each 64-row square using that key.
  for(let j=0;j<r.length;j+=64) {
    const block=r.slice(j,j+64)
    blocks[block.some(z=>z[2]==='c16')?0:1].push(...block)
  }
  return blocks.map(recompute)
}
const d=JSON.parse(fs.readFileSync(0,'utf8'))
const live=process.argv[2]==='--projection'
assert.equal(process.argv.length,live?3:2)
assert.equal(d.kind,live?'screen projection':'CPU fixture')
if(!live)assert.equal(d.negative,64)
assert.ok(d.panels.length>=1&&d.panels.length<=3)
assert.deepEqual(d.panels.map(v=>v[0]),[106,'trial',113].slice(0,live?d.panels.length:3))
let total=0,recalc=0
for(const [k,r,x] of d.panels) {
  const z=panels(k,r)
  assert.deepEqual(z,x)
  total+=r.length
  recalc+=z.length*8*(1+6+15)
}
assert.equal(total,(d.panels.length+1)*384)
assert.equal(recalc,(d.panels.length+1)*176)
console.log(d.kind,'matched',total,'timing vectors and',recalc,'paired subsets')
