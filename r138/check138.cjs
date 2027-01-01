'use strict'
const path=require('node:path'),fs=require('node:fs'),hash=require('node:crypto'),zlib=require('node:zlib')
const assert=require('node:assert/strict')
let root=path.dirname(__dirname)
if(!fs.existsSync(path.join(root,'r130')))root=path.join(root,'release')
const read=f=>fs.readFileSync(path.join(__dirname,f))
const get=(n,f)=>fs.readFileSync(path.join(root,'r'+n,f))
const sha=b=>hash.createHash('sha256').update(b).digest('hex')
const orders=[[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]]
const names=['byte','word','xor']
function summarize(series){
 const v=series.toSorted((a,b)=>a-b)
 const n=v.length
 assert(n>0&&v.every(x=>Number.isSafeInteger(x)&&x>0&&x<1e9))
 return {n,total:v.reduce((a,b)=>a+b,0),median_x2:v[Math.floor(n/2)]+v[Math.floor((n-1)/2)],
         p95:v[Math.ceil(n*19/20)-1],high:v[n-1]}
}
function compare(t){
 const d={}
 for(let j=0;j<3;j++){
   const row=d[names[j]]=summarize(t.map(x=>x[j]))
   if(j){
     row.faster=t.filter(a=>a[j]<a[0]).length
     row.saved=d.byte.total-row.total
   }
 }
 return d
}
function trace(t,direction){
  const indices=[0,1,2].flatMap(i=>Array(8).fill(i))
  for(const size of [352,16])for(let i=3;i<9;i++)indices.push(...Array(size).fill(i))
  assert.equal(t.length,2232)
  const inputs=Array.from({length:9},()=>[]),all=[]
  const slots=names.map(()=>names.map(()=>[]))
  for(let [i,line] of t.entries()){
      const [index,permutation,...v]=line
      assert.equal(line.length,5)
      assert.equal(indices[i],index)
      const actual=direction===0?orders[i%6]:orders[i%6].toReversed()
      assert.deepEqual(orders[permutation],actual)
      const matched=[]
      for(const [j,method] of actual.entries()){
          slots[j][method].push(v[j])
          matched[method]=v[j]
      }
      all.push(matched)
      inputs[index].push(matched)
  }
  const position=slots.map(p=>p.map(x=>{assert.equal(x.length,744);return summarize(x)}))
  return {all:compare(all),position,inputs:inputs.map(compare)}
}
function examine(d){
 const code={'118':sha(get(118,'SHA256SUMS')),'130':sha(get(130,'SHA256SUMS'))}
 for(const f of ['base','fill','time','study'])code[f+'138.py']=sha(read(f+'138.py'))
 assert.deepEqual(d.code,code)
 const length=2*16384+4*4177920
 assert.deepEqual([d.kind,d.version,d.body,d.length,d.programs],['CPU prefill',138,16711680,length,names])
 const outputs=JSON.parse(get(136,'chains136.json')).cases.filter(x=>x.direct==='c1').map(v=>v.output)
 assert.equal(outputs.length,9)
 assert.deepEqual(d.hashes.map(x=>x[0]),outputs)
 for(const pair of d.hashes)assert(pair.length===2&&/^[0-9a-f]{64}$/.test(pair[1]))
 assert.equal(d.trials.length,2)
 const rounds=d.trials.map(trace)
 const total_calls=2*3*2232,compared_bytes=total_calls*length
 assert.equal(compared_bytes,d.compare_bytes)
 return {rounds,total_calls,compared_bytes,gpu:null,throughput:null}
}
function self(){
 // Check complement equivalence independently, at every byte position of a 64-bit integer.
 const bytes=Buffer.alloc(8)
 let n=0
 for(let i=0;i<8;i++)for(let v=0;v<256;v++){
    for(let k=0;k<8;k++)bytes[k]=k===i?v:(k*37+v)&255
    const f=bytes.readBigUInt64LE(0)^0xffffffffffffffffn
    for(let k=0;k<8;k++)assert.equal(Number(f>>BigInt(8*k)&255n),255-bytes[k])
    n++
 }
 return n
}
function main(){
 const raw=read('times138.json.gz')
 const d=JSON.parse(zlib.gunzipSync(raw,{maxOutputLength:1024000}))
 const result=JSON.parse(read('summary138.json'))
 assert.deepEqual(result,{raw:sha(raw),summary:examine(d)})
 for(const [tbl,k,val] of [[d.trials[0][0],0,2],[d.trials[1][17],1,1],[d.trials[1][439],4,0],
               [d.trials[1][100],3,2.5],[d,'compare_bytes',0],[d,'kind','device'],[d.code,'118','0']]){
   const prev=tbl[k]
   tbl[k]=val
   try{assert.throws(()=>examine(d))}finally{tbl[k]=prev}
 }
 console.log('CPU complement patterns',self(),'measurements',result.summary.total_calls,'bytes',result.summary.compared_bytes)
}
if(require.main===module)main()
module.exports={self,trace,examine}
