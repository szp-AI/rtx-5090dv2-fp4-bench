// Independent enumeration of finite repeated-byte FP32 values and first outputs.
'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
let parent=path.dirname(__dirname)
if(!fs.existsSync(path.join(parent,'r114')))parent=path.join(parent,'release')
const hash=v=>crypto.createHash('sha256').update(v).digest('hex')
function read(d,n,h){
  const raw=fs.readFileSync(path.join(d,n))
  if(h)assert.equal(hash(raw),h)
  return JSON.parse(raw)
}
const seal='224e244dedd95a5a00634d40dddde594806a15b7f9cb30b80966c7a39f754645'
const x=read(__dirname,'bytes135.json',seal), p=read(__dirname,'policy135.json')
const d=read(parent,'r114/domain114.json','434f5f885c0219564c3bbd1877959860590328be42b261cc4f89b12ab5544749')
const ret=read(parent,'r112/prefix112.json').results[0].returned[6]
const W=4177920, word=Buffer.alloc(4)
function rep(t){return Math.abs(word.fill(t).readFloatLE())}
function put(s,v){
  word.writeFloatLE(v)
  assert.ok(Number.isFinite(v)&&Object.is(word.readFloatLE(),v))
  word.forEach(b=>s.add(b))
}
const range=Array.from({length:256},(_,i)=>i)
const strength=range.filter(i=>Number.isFinite(rep(i))&&rep(i)>=rep(112))
const alphabet={},all=new Set()
for(const [h,parts] of Object.entries(x.outputs)){
  assert.equal(parts.length,4)
  const set=alphabet[h]=new Set()
  for(const hist of parts){
    let sum=0,prev=-1
    for(const [v,n] of hist){
      assert.ok(Number.isInteger(v)&&v>prev&&v<256&&Number.isInteger(n)&&n>0)
      prev=v;sum+=n;all.add(v);set.add(v)
    }
    assert.equal(sum,W)
  }
}
assert.equal(Object.keys(alphabet).length,172)
assert.deepEqual(range.filter(v=>!all.has(v)),[33])
assert.equal(Math.fround(1+rep(33)),1)
const rounds=[16,24,31,32,64,32].map(n=>8*Math.floor(4096/n))
assert.deepEqual(x.first,{c16:rounds[0],c24:rounds[1],c31:rounds[2],c32:rounds[3],c64:rounds[4],d32:rounds[5]})
assert.equal(Object.keys(x.chains).length,24)
for(const [h,counts] of Object.entries(x.chains)){
  const bins=Array.from({length:4},()=>Array(256).fill(0))
  for(const [u,n] of counts){
    word.writeUInt32LE(u)
    for(let i=0;i<4;i++)bins[i][word[i]]+=n
    const y=word.readFloatLE()/32768
    rounds.forEach(r=>put(alphabet[h],y*r))
  }
  bins.forEach((bin,i)=>assert.deepEqual(bin.flatMap((n,v)=>n?[[v,n]]:[]),x.outputs[h][i]))
}
const screen=new Set()
for(const [h,c] of x.uses.profile){
  assert.equal(c,1)
  for(const t of alphabet[h])screen.add(t)
}
const final=d.absolute.flatMap(z=>[-16384*z,16384*z]).sort((x,y)=>x-y)
assert.deepEqual(d.possible_final,final)
for(const v of final){
  put(screen,v)
  rounds.forEach(n=>put(screen,v/32768*n))
  for(let j=1;j<=30;j++)put(screen,v/4096*Math.floor(4096*j/31))
}
const options=strength.filter(t=>!screen.has(t))
assert.deepEqual(options,[118,123])
const fixed=Object.entries(x.uses).filter(([k])=>k!=='profile').flatMap(q=>q[1])
const viable=[]
for(const a of options)for(const b of options){
  const swap=fixed.filter(([h])=>alphabet[h].has(a))
  if(swap.every(([h])=>!alphabet[h].has(b))){
    viable.push([swap.reduce((s,r)=>s+r[1],0),a,b,[...new Set(swap.map(z=>z[0]))].sort()])
  }
}
viable.sort((a,b)=>a[0]-b[0])
assert.deepEqual(viable.map(z=>z.slice(0,3)),[[66,123,118],[364,118,123]])
const [secondary_uses,primary,secondary,exceptions]=viable[0]
const classes={}
let old_proof_bytes=0
for(const [k,items] of Object.entries(x.uses)){
  let uses=0,old_bytes=0,switches=0
  for(const [h,n] of items){
    const swap=exceptions.includes(h)
    uses+=n;switches+=swap?n:0
    for(const pos of x.outputs[h])for(const [v,count] of pos){
      assert.notEqual(v,swap?secondary:primary)
      if(v===112)old_bytes+=n*count
    }
  }
  if(k!=='profile')old_proof_bytes+=old_bytes
  classes[k]={references:items.length,uses,old_bytes,new_bytes:0,switches}
}
assert.equal(old_proof_bytes,69235464)
assert.equal(x.intermediate.anchor,ret)
const counts=x.intermediate.counts
assert.equal(counts.length,256)
assert.ok(counts.every(v=>v>0))
assert.equal(counts.reduce((a,b)=>a+b),W*4*6)
const interest=[112,primary,secondary]
const sample_mask_cases=interest.map(t=>{
  const identical=[]
  for(const v of final){
    word.writeFloatLE(v)
    const before=word.readUInt32LE()
    for(let m=1;m<16;m++){
      let changed=before
      for(let i=0;i<4;i++)if(m&(1<<i))changed^=(word[i]^t)<<(8*i)
      if((changed>>>0)===before)identical.push([v,m])
    }
  }
  return {token:t,identical,changed:final.length*15-identical.length}
})
const joint={hardware:false,throughput:null,retained:seal,original:112,primary,secondary,
  primary_uses:fixed.reduce((s,r)=>s+r[1],0)-secondary_uses,secondary_uses,exceptions,
  strong_tokens:strength,timed_tokens:options,classes,old_proof_bytes,
  intermediate_counts:interest.map(t=>counts[t]),sample_mask_cases}
assert.deepEqual(joint,p)
console.log('CPU only',strength.length,'patterns,',Object.keys(alphabet).length,'reference arrays, first writes, 3 x 510 tests')
