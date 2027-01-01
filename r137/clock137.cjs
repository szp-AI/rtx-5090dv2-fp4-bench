'use strict'
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),z=require('node:zlib')
const assert=require('node:assert/strict')
const folder=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r134'))?'..':'../release')
const base=require(path.join(folder,'r134','check134.cjs'))
const hash=v=>crypto.createHash('sha256').update(v).digest('hex')
const get=(d,f)=>fs.readFileSync(path.resolve(d,f))
const gun=b=>JSON.parse(z.gunzipSync(b,{maxOutputLength:80*1024*1024}))
function round(x){
 const k=Math.floor(x),remainder=x-k
 return remainder===0.5?k+k%2:Math.round(x)
}
// Independent forward control. A binary32 millisecond value multiplied by 10^6
// has enough precision in binary64 to resolve a half-nanosecond tie exactly.
function valid(n){
 return Number.isSafeInteger(n)&&n>0&&n<1200000000&&round(Math.fround(n/1000000)*1000000)===n
}
function history(){
 const raw=get(__dirname,'history137.json')
 assert.equal(hash(raw),'f1a58d5fc116bdbbe2b2f23c22bef29773d54eb637733fe8dfe632402378f080')
 const d=JSON.parse(raw),rows=[]
 function check(source,file,set){
   const width=[70,73,74].includes(source)?6:1
   assert(set.length>0)
   let minimum_ns=Infinity,maximum_ns=0
   const count=set.length*width,b=Buffer.alloc(count*4)
   let off=0
   for(const row of set){
     assert.equal(row.length,width)
     for(const n of row){
       assert(valid(n))
       b.writeUInt32LE(n,off);off+=4
       minimum_ns=Math.min(minimum_ns,n)
       maximum_ns=Math.max(maximum_ns,n)
     }
   }
   rows.push({source,file,rows:set.length,count,minimum_ns,maximum_ns,u32le:hash(b)})
 }
 for(const [key,seal] of Object.entries(d.pins)){
   const n=Number(key),dir=path.resolve(folder,'r'+key),meta=get(dir,'SHA256SUMS')
   assert.equal(hash(meta),seal)
   const index=new Map()
   for(const line of meta.toString().split(/\r?\n/)){
     if(!line.endsWith('.json.gz'))continue
     const [h,file]=line.split('  ')
     assert.equal(path.basename(file),file)
     index.set(file,h)
   }
   const files=Array.from(index.keys()).sort()
   const extract=file=>{
     const data=get(dir,file)
     assert.equal(hash(data),index.get(file))
     return gun(data)
   }
   if(n===74){
      for(const label of ['pilot','duration']){
         let size=0
         const pieces=files.filter(x=>x.startsWith(label)).map((f,i)=>{
            const q=extract(f)
            assert.deepEqual([f,q.sequence,q.offset,q.mode],[label+String(i).padStart(2,'0')+'.json.gz',i,size,label])
            const b=Buffer.from(q.bytes,'base64')
            size+=b.length
            return b
         })
         const q=gun(Buffer.concat(pieces))
         assert.equal(q.mode,label)
         assert.equal(q.complete,true)
         check(n,label,q.segment.rows.map(r=>r.slice(8,14)))
      }
   }else for(const file of files){
      const q=extract(file)
      check(n,file,[70,73].includes(n)?q.segments.flatMap(s=>s.rows.map(r=>r.slice(8,14))):q.rows.map(r=>[r.event_ns]))
   }
 }
 assert.deepEqual(rows,d.series)
 assert.equal(rows.length,16)
 assert.equal(rows.reduce((s,r)=>s+r.count,0),409374)
}
function screens(d){
 const prior=base.check(d),counts=[]
 for(const r of d.records)if([106,'trial',113].includes(r.stage)){
    assert(r.vectors.length>0&&r.vectors.every(row=>valid(row[4])),'non-binary32 event')
    counts.push([r.stage,r.vectors.length])
 }
 assert.deepEqual(counts,prior.map(x=>[x.stage,x.checked]))
 return counts
}
function test(){
 assert.equal(round(7812.5),7812)
 assert.equal(round(23437.5),23438)
 let failures=0
 for(let x=30500000;x<=30540740;x++)if(!valid(x))failures++
 assert.equal(failures,19381)
 assert(valid(30500000)&&!valid(30500001)&&valid(30500111-100006)&&valid(30500111+100006))
 for(const x of [0,false,'30500000',1200000000,1.2,NaN])assert(!valid(x))
}
if(require.main===module){
 test()
 assert.equal(process.argv.length,3)
 const arg=process.argv[2]
 if(arg==='--history'){
   history()
   console.log('409374 reconstructed historical events, 19381 impossible test values')
 }else if(arg==='--pipe'){
   const q=JSON.parse(fs.readFileSync(0,'utf8'))
   assert.deepEqual(screens(q),[[106,1854],['trial',2232],[113,1080]])
   const r=q.records[2],row=r.vectors[10]
   row[4]=30500001
   q.timing_digest=base.id(q.records)
   base.check(q)
   assert.throws(()=>screens(q),/non-binary32 event/)
   console.log('5166 synthetic event clocks. An impossible value with a renewed digest is rejected.')
 }else{
   const raw=fs.readFileSync(arg,'utf8'),q=JSON.parse(raw)
   assert.equal(raw,base.canonical(q)+'\n')
   console.log(JSON.stringify({all_checked:screens(q),scope:'clocks only'}))
 }
}
module.exports={valid,screens}
