'use strict'
// SM-by-SM interval merging on the CPU. Compute elapsed time and cycle totals independently.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),crypto=require('node:crypto')
const assert=require('node:assert/strict')
const get=n=>JSON.parse(fs.readFileSync(path.join(__dirname,n+'.json')))
const tags=['q0','p2x4w8u32r','p4x2w8u32r','c4x64']
function union(r){
  let prev=0,t=0
  for(const [a,b] of r.sort((x,y)=>x[0]-y[0])){
    t+=Math.max(0,b-Math.max(prev,a));prev=Math.max(prev,b)
  }
  return t
}
function marked(buf,event){
  assert.ok(buf.length>0&&buf.length%32===0)
  const u=new Map(),longest=new Map()
  let first=Infinity,last=0
  for(let i=0;i<buf.length;i+=32){
    const a=buf.readUInt32LE(i),b=buf.readUInt32LE(i+4)
    const [x,y,n]=[8,16,24].map(p=>Number(buf.readBigUInt64LE(i+p)))
    if(a!==b||x>=y||y>=2e9||n<=0||!Number.isSafeInteger(n))return null
    if(!u.has(a))u.set(a,[])
    u.get(a).push([x,y]);longest.set(a,Math.max(n,longest.get(a)??0))
    first=Math.min(first,x);last=Math.max(last,y)
  }
  assert.equal(first,0)
  if(last*100>105*event||u.size>170)return null
  const ns=[...u.values()].reduce((s,r)=>s+union(r),0),t=[...longest.values()]
  return [event,last,ns,u.size,Math.min(...t),Math.max(...t),t.reduce((x,y)=>x+y,0)]
}
function rebuild(folder){
  const open=n=>z.gunzipSync(fs.readFileSync(path.join(folder,n)))
  const q=JSON.parse(open('markers.json.gz')),trace=open('warps.bin.gz'),arm=get('warp_compile')
  const cases=Object.fromEntries(tags.map(k=>[k,{markers:[],control_ns:[]}]))
  const initial=tags.concat(tags.map(k=>k+'_m'))
  const seq=initial.concat([...initial].reverse())
  for(let j=0;j<4;j++){
    const round=tags.map((_,i)=>tags[(i+j)%4]).flatMap(x=>[x,x+'_m'])
    seq.push(...round,...round.reverse())
  }
  assert.equal(q.rows.length,seq.length)
  let cursor=0
  for(let i=0;i<seq.length;i++){
    const r=q.rows[i],tag=seq[i],e=r.event
    assert.equal(r.tag,tag);assert.ok(r.errors===0&&r.boundaries===true&&r.words===4177920)
    assert.equal(r.phase,i<8?'layout':i<16?'warm':i%16<8?'forward':'reverse')
    assert.equal(r.index,i<16?i>>3:3+(i>>4))
    assert.ok(Number.isSafeInteger(e)&&e>0&&e<1e9)
    if(tag.endsWith('_m')){
      const length=arm[tag].warps*32,buf=trace.subarray(cursor,cursor+length)
      assert.equal(buf.length,length);cursor+=length
      assert.equal(crypto.createHash('sha256').update(buf).digest('hex'),r.digest)
      if(i>=16)cases[tag.slice(0,-2)].markers.push(marked(buf,e))
    }else{
      assert.equal(r.digest,null)
      if(i>=16)cases[tag].control_ns.push(e)
    }
  }
  assert.equal(cursor,trace.length)
  return {format:'clock64-observed-1',reported_peak_mhz:Math.max(...q.samples.map(r=>r.clock)),
    fields:'event_ns span_ns union_sm_ns count min_cycles max_cycles sum_longest_cycles'.split(' '),
    cases,device_pass:null}
}
function metrics(d){
  const x={}
  for(const tag of tags){
    const v=d.cases[tag]
    assert.ok(v.markers.length===8&&v.control_ns.length===8)
    const n=v.markers.filter(Boolean).length
    if(n<8){x[tag]={valid:n};continue}
    const sum=i=>v.markers.reduce((s,r)=>s+r[i],0)
    const ops=8*510*128*64*128*65536*2
    x[tag]={valid:n,units:Math.min(...v.markers.map(r=>r[3])),observed:sum(2)/sum(1)/170,
      control:ops/1000/v.control_ns.reduce((s,e)=>s+e),marked:ops/1000/sum(0),
      full:ops/1000*170/sum(2),normalized:ops/sum(6)*170*d.reported_peak_mhz/1e6}
  }
  return x
}
if(require.main===module){
  const d=get('warp_cycles')
  if(process.argv[2])assert.deepEqual(rebuild(process.argv[2]),d)
  console.log(metrics(d))
}
module.exports={marked,union,rebuild,metrics}

