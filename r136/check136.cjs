'use strict'
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const assert=require('node:assert/strict')
let root=path.dirname(__dirname)
if(!fs.existsSync(path.join(root,'r131')))root=path.join(root,'release')
const raw=name=>fs.readFileSync(path.join(root,name))
const get=name=>JSON.parse(raw(name))
const digest=b=>crypto.createHash('sha256').update(b).digest('hex')
const graph=JSON.parse(fs.readFileSync(path.join(__dirname,'chains136.json')))
const arms=get('r104/images104.json').images.carry
const locks=Object.fromEntries(['131','135'].map(n=>[n,digest(raw('r'+n+'/SHA256SUMS'))]))
const outputs=get('r95/inputs95.json').data.samples.map(x=>x.output_sha256)
outputs[0]=get('r96/probe96.json').case.output
assert.equal(new Set(outputs).size,9)
assert.equal(digest(raw('r104/carry104.cu')),arms.source)
assert.equal(arms.nt,128)
const cases=[]
for(let i=0;i<9;i++)for(const n of [1,16,24,31,32,64]){
  const length=i?n:1
  const sequence=[]
  let rest=0
  for(let j=0;j<length;j++){
    rest+=4096
    const count=Math.floor(rest/length)
    rest-=count*length
    sequence.push([i?count*8:1,Number(j>0)])
  }
  assert.equal(rest,0)
  const logical_ops=510*128*64*128*2*2*(i?32768:1)
  cases.push({index:i,direct:'c'+n,graph:'g'+n,sequence,nodes:length,edges:length-1,
    tensor_instructions:logical_ops/(16*8*128*2),logical_ops,output:outputs[i]})
}
assert.deepEqual(graph,{locks,series:'4c0dc25e845446f19977e30d843ee72f01a0e838d0ce4e095ab396e95272cfaa',
  primary:get('r135/policy135.json').primary,host_only:true,measured_TOPS:null,module:arms.image,
  grid:510,threads:128,words:510*128*64,graphs:54,nodes:1350,edges:1296,layouts:6,cases})
console.log('54 planned graphs, 48 full commands, 1296 dependencies, no device timing')
