'use strict'
// Re-index the original launch stream by input, paired turn and absolute slot.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),z=require('node:zlib')
const c=require('./check142.cjs')
a.equal(c.history(),576)
const local=f=>JSON.parse(fs.readFileSync(path.join(__dirname,f)))
const h=local('history142.json').records[2],d=JSON.parse(z.gunzipSync(fs.readFileSync(path.join(c.root,'r78/capture78.json.gz'))))
const cells=new Map(),bits=[],by_position=Array(6).fill(0)
const rows=d.rows.filter(x=>x.tag==='half'&&['plain','profiled'].includes(x.phase))
a.equal(rows.length,576)
for(const [i,r] of d.rows.slice(12).entries()){
 if(r.tag!=='half')continue
 const g=Math.floor(i/48),pos=i%48,where=pos%16
 a.equal(where,r.slot)
 const key=[Math.floor(g/2),r.index,where].join('/')
 if(!cells.has(key))cells.set(key,Array(6))
 const k=3*Number(Boolean(d.groups[g]))+Math.floor(pos/16)
 const sample=r.event_ns<35000000
 a.equal(r.phase==='profiled',k===4)
 a.equal(sample,r.wall_ns<35000000)
 a.equal(sample,r.inside_ns<35000000)
 a.equal(cells.get(key)[k],undefined)
 cells.get(key)[k]=sample
 if(sample)by_position[k]++
 if(k===4){
  const index=Math.floor(g/2)*16+where
  a.equal(r.event_ns,h.events[index])
  bits.push({g,sample,ns:BigInt(r.event_ns),v:h.counts[index].map(BigInt)})
 }
}
a.equal(cells.size,96)
const groups=Array.from(cells.values())
a(groups.every(m=>m.filter(v=>typeof v==='boolean').length===6))
const split=[[1,0],[3,0],[3,1],[3,4],[2,1]]
function summarize(set){
 let num=0n,den=1n,total=0n
 const sum=Array(5).fill(0n)
 for(const {ns,v} of set){
    num=num*v[0]+ns*v[1]*den
    den*=v[0]
    total+=ns
    v.forEach((x,i)=>sum[i]+=x)
 }
 const n=BigInt(set.length)
 return {n:set.length,ns:Number(total),weighted_active_floor_ns:Number(num/(n*den)),
  weighted_remaining_floor_ns:Number((total*den-num)/(n*den)),ratios_ppb:split.map(([i,j])=>Number(sum[i]*1000000000n/sum[j]))}
}
const f=bits.filter(v=>v.sample),s=bits.filter(v=>!v.sample)
const pairs=f.flatMap(x=>s.filter(y=>y.g===x.g).map(y=>[x.v,y.v]))
function mixed(m){return m.includes(true)&&m.includes(false)}
const actual={source:h.source,cut_ns:35000000,fast:summarize(f),slow:summarize(s),by_position,
 mixed_all:groups.filter(mixed).length,mixed_plain:groups.filter(m=>mixed(m.filter((_,i)=>i!==4))).length,
 flips:groups.filter(m=>m[3]===m[5]&&m[4]!==m[3]).length,pairs:pairs.length,
 slow_lower:split.map(([x,y])=>pairs.filter(([f,s])=>f[x]*s[y]>s[x]*f[y]).length)}
a.deepEqual(actual,local('bands142.json'))
console.log('R78 half, matched input and slot',groups.length,actual.mixed_plain,actual.mixed_all)
