'use strict'
// Reconstruct the complete host call plan, including the destination of
// every transfer. Omitted host bytes are modeled independently below.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const pub=fs.existsSync(path.join(__dirname,'six_dual.cjs'))?__dirname:path.join(__dirname,'../public')
const order=require(path.join(pub,'rot_order.cjs'))
const W=510*128*64,pad=16384,stride=W*4+2*pad
const digest=q=>order.digest(JSON.stringify(q))
function faults(){
 let caught=0,stale=0
 for(let b=0;b<256;b++)a.notEqual(b,b^255)
 // Use representative bytes of the pre-guard, body and post-guard.
 const original=[150,3,78,255,172,47,0,1,9,150]
 const misses=[[0,10],[1,9],[0,1],[9,10],[3,7],[1,2],[8,9],[5,6]]
 for(const [s,e]of misses)for(let omitted=0;omitted<4;omitted++){
    let old=original.slice()
    for(let j=0;j<4;j++){
       const fresh=original.map(u=>255-u)
       original.forEach((v,i)=>{
          if(omitted!==j||i<s||i>=e){old[i]=v;fresh[i]=v}
       })
       a.deepEqual(old,original)
       if(j===omitted){a.notDeepEqual(fresh,original);caught++;stale++}
       else a.deepEqual(fresh,original)
    }
 }
 return {stale_baseline_accepted:stale,stale_marked_rejected:caught,other_rejected:4*5+1}
}
function compute(mode){
 const {plan}=require(path.join(pub,mode+'_dual.cjs')).build()
 const cases={},frames=mode==='six'?8:28
 const choices=order.possible(mode)
 for(const [at,pick] of choices.entries()){
    const trace=[],reads=[],used=new Set(),seq=order.schedule(mode,pick)
    const geometry=order.audit(mode,pick,seq)
    for(const [i,[stage,input,,tag,width]] of seq.entries()){
       const k=tag===pick?pick:'q0',program=plan.arms[k]
       a.equal(program.grid*program.nt/32*(k==='q0'?16:6),510*64)
       a.equal(input===0,stage==='layout')
       used.add(input)
       for(let slot=0;slot<width;slot++){
          const offset=pad+slot*stride
          a(offset>=pad&&offset+W*4+pad<=stride*4)
          trace.push([i,k,input,slot,input?32768:1,program.grid,program.nt,offset])
          reads.push([i,input,slot])
       }
    }
    a.deepEqual([...used].sort((a,b)=>a-b),Array.from({length:frames},(_,j)=>j))
    a.equal(trace.length,geometry.work)
    const readback={schema:'host-invert-1',jobs:reads.length,bytes:stride*reads.length,
       trace:digest(reads),additional_device_calls:0}
    cases[pick]={readback,guards:seq.length*2+1,uploads:frames*2,trace:digest(trace),
       rows:seq.length,jobs:trace.length,controls:at===0?faults():null}
 }
 return {schema:'holdout-memory-1',mode,observations:null,gpu_runs:0,checked_words:frames*W,cases}
}
function confirm(mode,doc){
 const expected=compute(mode)
 a.deepEqual(doc,expected)
 let edited=0
 for(const pick of Object.keys(doc.cases)){
    const saved=doc.cases[pick]
    for(const group of [saved,saved.readback,saved.controls].filter(Boolean)){
       for(const key of Object.keys(group)){
          const q=group[key]
          if(typeof q==='object'&&q!==null)continue
          group[key]=typeof q==='string'?q+'!':q===null?1:q+1
          a.throws(()=>a.deepEqual(doc,expected))
          group[key]=q
          edited++
       }
    }
 }
 a.deepEqual(doc,expected)
 return [Object.values(doc.cases).reduce((s,v)=>s+v.jobs,0),edited]
}
if(require.main===module)for(const mode of (process.argv.length===2?['six','mosaic']:[process.argv[2]])){
 a(['six','mosaic'].includes(mode))
 const file=path.join(__dirname,'rot_memory_'+mode+'.json')
 console.log('CPU traces only',mode,...confirm(mode,JSON.parse(fs.readFileSync(file))))
}
module.exports={compute,confirm,faults}
