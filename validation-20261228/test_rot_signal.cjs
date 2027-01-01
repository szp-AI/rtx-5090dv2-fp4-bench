'use strict'
const a=require('node:assert/strict'),z=require('node:zlib'),fs=require('node:fs'),path=require('node:path')
const home=fs.existsSync(path.join(__dirname,'bound_pair.cjs'))?__dirname:path.resolve(__dirname,'../public')
const API=mode=>require(path.join(home,mode+'_dual.cjs'))
const gate=require('./rot_signal.cjs'),order=require('./rot_order.cjs')
function build(mode,name){
 const {seq}=API(mode).build()
 const first=order.possible(mode)[0]
 let t=1000
 const out=[]
 for(const [phase,index,side,tag,count]of seq){
   let ms=count===1?30:31
   if(tag===name||name==='partial'&&tag===first&&side===1||name==='tie'&&!tag.startsWith('q0'))ms--
   const event_ns=ms*1000000*count,wall_ns=event_ns+20000,begin_ns=t+100000,end_ns=begin_ns+wall_ns
   out.push({phase,index,side,tag,count,words:count*4177920,errors:0,boundaries:true,include_start:t,begin_ns,
             end_ns,checked_ns:end_ns+2000000,event_ns,wall_ns})
   t=end_ns+3000000
 }
 return out
}
function canonical(x){
 if(Array.isArray(x))return '['+x.map(canonical).join(',')+']'
 if(x&&typeof x==='object')return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}'
 return JSON.stringify(x)
}
const ins=JSON.parse(fs.readFileSync(0,'utf8'))
a.equal(ins.kind,'simulation')
for(const [l,r,w,value]of ins.bounds)a.deepEqual(gate.level(l,r,w),value)
for(const [mode,name,expected]of ins.results)a.deepEqual(gate.signal(mode,build(mode,name)),expected)
let bad=0
for(const [mode,doc]of Object.entries(ins.altered)){
 const raw=z.gzipSync(canonical(doc))
 const app=API(mode)
 a.equal(app.audit(raw,true).kind,'simulation')
 a.throws(()=>app.audit(raw,false))
 a.throws(()=>gate.signal(mode,doc.rows));bad++
 const clean=build(mode,null)
 for(const v of clean){
   const t=v.event_ns;v.event_ns=t+1
   a(!gate.compatible(t+1))
   a.throws(()=>gate.clocks([v]));bad++
   v.event_ns=t
 }
}
a.equal(bad,2276)
console.log('Synthetic only. Thresholds, nominees, timings',ins.bounds.length,ins.results.length,bad)
