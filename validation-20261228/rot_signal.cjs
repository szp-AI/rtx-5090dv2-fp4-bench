'use strict'
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),a=require('node:assert/strict')
const d=require('./rot_order.cjs')
const pub=fs.existsSync(path.join(__dirname,'bound_pair.cjs'))?__dirname:path.resolve(__dirname,'../public')
const ops=70093866270720n
function compatible(t){
  if(!Number.isSafeInteger(t)||t<1||t>=1200000000)return false
  if(t<16000000)return true
  // Compare twice the target with the exact output grid in this exponent band.
  let bins=524288n
  for(let threshold=32000000;threshold<=t;threshold*=2)bins/=2n
  const ticks=BigInt(t)*bins,low=ticks/1000000n
  for(const m of [low,low+1n]){
    const signed=2n*(ticks-1000000n*m),distance=signed<0n?-signed:signed
    if(distance<bins||distance===bins&&t%2===0)return true
  }
  return false
}
function clocks(rows){
 let last=0,tight=0
 for(const r of rows){
   const {event_ns:e,wall_ns:w,include_start:i,begin_ns:b,end_ns:c,checked_ns:y}=r
   a(compatible(e));a([i,b,c,y,w].every(Number.isSafeInteger))
   a(last<=i&&i<b&&b<c&&c<y&&w===c-b&&w<1400000000);last=y
   a(r.errors===0&&r.boundaries===true&&[1,4].includes(r.count)&&r.words===4177920*r.count)
   const head=BigInt(w)*1000n+2000000n
   a(BigInt(e)<=(head+1000000000n)/999n)
   tight+=Number(BigInt(e)>head/999n)
 }
 return tight
}
function level(ns,ref,n){
 a([ns,ref,n].every(x=>Number.isSafeInteger(x)&&x>0))
 const t=BigInt(ns),opsN=ops*BigInt(n)
 const absolute=t<=(opsN-1n)/2311780n,fine=t<=(10n*opsN-1n)/23117824n
 const relative=(BigInt(ref)-t)*25000n>561n*t
 return {ns,ref,absolute,fine,relative,signal:absolute||relative,target:t<=opsN/3352000n}
}
function compare(group,tag,baseline){
 const samples=t=>group.filter(r=>r.tag===t).sort((u,v)=>u.index-v.index)
 const l=samples(tag),r=samples(baseline)
 a(l.length);a.deepEqual(l.map(v=>v.index),r.map(v=>v.index))
 const sum=(a,k)=>a.reduce((t,v)=>t+v[k],0)
 return Object.fromEntries(['wall_ns','event_ns'].map(axis=>[axis,level(sum(l,axis),sum(r,axis),4*l.length)]))
}
function signal(mode,rows){
 const {seq}=require(path.join(pub,mode==='six'?'six_dual.cjs':'mosaic_dual.cjs')).build()
 a.deepEqual(rows.map(r=>[r.phase,r.index,r.side,r.tag,r.count]),seq)
 const tight=clocks(rows)
 const q=rows.filter(v=>v.phase==='probe')
 a.equal(q.length,200)
 const scores={},names=[]
 for(const tag of d.possible(mode)){
   let probes=[]
   if(mode==='six')probes=q
   else for(let j=0;j<q.length;j+=5){
     const group=q.slice(j,j+5)
     if(group.some(r=>r.tag===tag))probes.push(...group)
   }
   const compute=base=>[0,1].map(side=>compare(probes.filter(x=>x.side===side),tag,base))
   const directions=compute('q0'),repeat=mode==='six'?compute('q0_repeat'):null
   const signals=directions.flatMap(r=>Object.values(r)).filter(x=>x.signal).length
   scores[tag]={directions,repeat,signals}
   if(signals)names.push(tag)
 }
 function metrics(t){
   const s=scores[t],z=s.directions.map(v=>v.wall_ns.ns)
   return [s.signals===4?0:1,Math.max(...z),z[0]+z[1]]
 }
 names.sort((x,y)=>{
   const i=metrics(x),j=metrics(y)
   return i[0]-j[0]||i[1]-j[1]||i[2]-j[2]||(x<y?-1:x>y?1:0)
 })
 return {schema:'direction-signal-1',mode,rows:rows.length,stricter_mismatches:tight,
   scores,ranking:names,proposed:names[0]??null,qualification:null}
}
function verify(mode,folder,summary){
 a(['six','mosaic'].includes(mode))
 const raw=s=>fs.readFileSync(path.join(folder,s))
 const data=raw('observed.json.gz'),record=JSON.parse(z.gunzipSync(data)),scope=JSON.parse(z.gunzipSync(raw('scope.json.gz')))
 const info=JSON.parse(raw('summary.json'))
 a(info.gap_ok)
 require(path.join(pub,'bound_pair.cjs')).verify(mode,data,info,scope)
 require(path.join(pub,'pair_limits.cjs')).check('scope',record,scope)
 const q=signal(mode,record.rows)
 a.deepEqual(q,summary)
 return q
}
if(require.main===module){
 a.equal(process.argv.length,5)
 const q=verify(process.argv[2],process.argv[3],JSON.parse(fs.readFileSync(process.argv[4])))
 console.log('Replayed original shortlist',q.mode,q.proposed,q.stricter_mismatches,'local seal checked separately')
}
module.exports={signal,verify,compatible,clocks,level,compare}
