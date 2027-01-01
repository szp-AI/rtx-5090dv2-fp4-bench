'use strict'
const a=require('node:assert/strict'),fs=require('node:fs'),p=require('node:path')
const v=require('./two_intervals.cjs')
const doc=JSON.parse(fs.readFileSync(p.join(__dirname,'two_ranges.json')))
function compare([dual,total,spans,e,ref]){
 const q=v.solve(dual,total,spans,e)
 for(const k of ['orders','bounds','original','measurement'])a.deepEqual(q[k],ref[k])
 const g=v.edges(dual,total,spans,e)
 for(const key of v.metrics)for(const [side,x]of ref.witness[key].entries()){
   v.check(x,g);a.equal(v.cost(x)[key],q.bounds[key][side])
 }
 return q
}
function examples(){
 a.equal(doc.schema,'joint-event-regions-1')
 a.equal(doc.tolerance_ns,2000);a.equal(doc.hardware,null)
 a.equal(doc.gpu_runs,0);a.equal(doc.qualification,null)
 a.deepEqual(doc.conditional,v.threshold())
 const t=doc.conditional.best_one_ns
 const names={mock:[0,0,1e7,0,11e6,1e7,22e6,22e6,35e6,35e6],
             carried:[0,0,t,0,t,t,2*t,2*t,3*t,3*t],edge:[0,0,28e6,10e6,75e6,28e6,56e6,56e6,83650000,83650000]}
 for(const [k,x]of Object.entries(names)){
   const r=doc.illustrations[k]
   a.deepEqual(r.slice(0,4),[true,v.ms(x[9]),[1,3,5,7].map(j=>[x[j],x[j+1],x[j+1]-x[j],x[9]-x[j+1]].map(v.ms)),2000])
   const result=compare(r)
   if(k==='edge')a(result.bounds.left[0]<=doc.conditional.budget_ns&&result.bounds.union[0]>doc.conditional.budget_ns)
 }
 const [dual,event_ns,spans]=doc.illustrations.mock
 a(dual)
 for(const tag of v.labels){
    const packet={tag,event_ns,spans}
    if(tag.startsWith('P/'))a.deepEqual(v.review(packet).bounds.overlap,[10994000,11002000])
    else a.throws(()=>v.review(packet))
 }
 a.throws(()=>v.review({tag:'P/unknown',event_ns,spans}))
}
examples()
if(process.argv[2]==='--pipe'){
 const [cases,invalid]=JSON.parse(fs.readFileSync(0))
 for(const ex of cases)compare(ex)
 for(const ex of invalid)a.throws(()=>v.solve(...ex))
 a.deepEqual([cases.length,invalid.length,cases.filter(x=>x[5]).length,cases.reduce((s,x)=>s+x[5],0)],[100,42,42,102218])
 a.equal(Math.max(...cases.map(x=>x[4].orders)),28)
 console.log('Cross-checked',cases.length,'networks and all witnesses. Rejected',invalid.length,'controls')
}else{
 a.equal(process.argv.length,2)
 console.log('Synthetic networks only',doc.conditional)
}
