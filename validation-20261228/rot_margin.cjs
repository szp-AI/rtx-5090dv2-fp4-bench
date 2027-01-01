'use strict'
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),order=require('./rot_order.cjs')
const here=__dirname,pub=fs.existsSync(path.join(here,'fp_margin.cjs'))?here:path.join(here,'../public')
const replay=require(path.join(pub,'fp_margin.cjs'))
const old=JSON.parse(fs.readFileSync(path.join(pub,'fp_margin.json')))
const data={}
for(const [r,b,where]of [[67,4,'measure'],[69,4,'measure'],[72,1,'score'],[78,1,'plain']]){
 const d=old.references[r]
 data[r]=replay.trace(process.argv[2],[r,b,where,d.n,d.sha256])
 a.deepEqual(data[r].doc,d)
}
const out={device:null,plans:{}}
for(const mode of ['six','mosaic']){
 const seq=order.schedule(mode),last=seq.length,limits=[[0,last-1,161],[0,last,163]]
 for(let i=0;i<last;i+=512)limits.push([i,Math.min(i+512,last),100])
 const bounds=[]
 for(const [first,stop,cap_s]of limits){
   const b={first,stop,cap_s,short:0,single:[0,0],quad:[0,0],changed:0}
   for(let j=0;j<stop;j++){
     const [phase,index,,name,n]=seq[j]
     if(index===0){a.equal(phase,'layout');b.short+=Number(j>=first);continue}
     const v=n===1?b.single:b.quad
     v[0]+=Number(j<first);v[1]++
     if(name==='pick'&&j>=first)b.changed+=n
   }
   bounds.push(b)
 }
 const sums={}
 for(const [r,{cost,short_ns,width}] of Object.entries(data)){
   sums[r]=cost.map((_,offset)=>{
     const cumulative=[0]
     for(const [,i,,,size]of seq){
       const t=size!==width?0:i===0?short_ns:cost[offset++%cost.length]
       cumulative.push(cumulative.at(-1)+t)
     }
     return bounds.map(v=>cumulative[v.stop]-cumulative[v.first])
   })
 }
 const pairs={}
 for(const m of [67,69])for(const n of [72,78])pairs[m+'-'+n]=replay.pair(bounds,sums[m],sums[n])
 out.plans[mode]={bounds,pairs}
}
a.deepEqual(out,JSON.parse(fs.readFileSync(path.join(here,'rot_margin.json'))))
console.log('Historical control rotations',Object.values(out.plans).map(x=>Object.values(x.pairs).reduce((s,v)=>s+v.cases,0)))
