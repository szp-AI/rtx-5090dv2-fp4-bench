'use strict'
// Replay every checked time as an ordered prefix. Search the integer extra
// cost at which a section would fail rather than dividing the slack.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const root=fs.existsSync(path.join(__dirname,'fp_margin.cjs'))?__dirname:path.resolve(__dirname,'../public')
const replay=require(path.join(root,'fp_margin.cjs')),order=require(path.join(root,'rot_order.cjs'))
function load(dir){
 const prior=JSON.parse(fs.readFileSync(path.join(root,'fp_margin.json'))).references
 const out={}
 for(const [n,width,stage] of [[67,4,'measure'],[69,4,'measure'],[72,1,'score'],[78,1,'plain']]){
    const r=prior[n]
    out[n]=replay.trace(dir,[n,width,stage,r.n,r.sha256])
    a.deepEqual(out[n].doc,r)
 }
 return out
}
function evaluate(seq,data){
 const end=seq.length
 const spans=[[0,end-1,161],[0,end,163]]
 for(let i=0;i<end;i+=512)spans.push([i,Math.min(i+512,end),100])
 const calls=[0],nom=[0]
 for(const [,k,,t,n]of seq){
    calls.push(calls.at(-1)+n);nom.push(nom.at(-1)+Number(t==='pick'&&k>0)*n)
 }
 const history={}
 for(const [label,{cost,short_ns,width}]of Object.entries(data)){
    history[label]=cost.map((_,idx)=>{
       const prefix=[0]
       for(const [,k,,,n]of seq)prefix.push(prefix.at(-1)+(n!==width?0:k?cost[idx++%cost.length]:short_ns))
       return spans.map(([l,r])=>prefix[r]-prefix[l])
    })
 }
 function pair(a,b,candidate_extra_ns){
   let lo=Infinity,hi=-Infinity
   const fit=Array(7).fill(0),first_limit=Array(spans.length).fill(0)
   for(const list of a)for(const row of b){
     const ranges=spans.map(([l,r,s],i)=>[(s-3)*1e9-list[i]-row[i]-(nom[r]-nom[l])*candidate_extra_ns,calls[r]-calls[l]])
     const fails=t=>ranges.findIndex(([u,n])=>n*t>=u)
     let y=0,n=1
     while(fails(n)===-1)n*=2
     while(y+1<n){
       const m=Math.floor((y+n)/2)
       if(fails(m)<0)y=m;else n=m
     }
     if(fails(y)!==-1)throw Error('base time')
     lo=Math.min(lo,y);hi=Math.max(hi,y)
     first_limit[fails(n)]++
     fit.forEach((_,k)=>{if(fails(k*1e6)<0)fit[k]++})
   }
   return {candidate_extra_ns,cases:a.length*b.length,ns_per_return:[lo,hi],fit,first_limit}
 }
 const out={}
 for(const r of [67,69])for(const s of [72,78])out[r+'-'+s]=[0,4e6].map(k=>pair(history[r],history[s],k))
 return out
}
function result(dir){
 const data=load(dir),plans={}
 for(const mode of ['six','mosaic'])plans[mode]=evaluate(order.schedule(mode),data)
 return {schema:'return-budget-1',reserve_ns:3e9,simulation:true,hardware:null,plans}
}
if(require.main===module){
 const doc=result(process.argv[2])
 a.deepEqual(doc,JSON.parse(fs.readFileSync(path.join(__dirname,'rot_budget.json'))))
 console.log('Replayed per-return budgets',Object.values(doc.plans).flatMap(Object.values).flat().reduce((s,x)=>s+x.cases,0))
}
module.exports={result}
