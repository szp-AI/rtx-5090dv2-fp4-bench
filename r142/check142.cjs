'use strict'
// Range-local integer tests. Input manifests and prepared launch order are fixed independently.
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict')
const {gunzipSync}=require('node:zlib'),crypto=require('node:crypto')
const sha=x=>crypto.createHash('sha256').update(x).digest('hex')
const home=path.dirname(__dirname),root=fs.existsSync(path.join(home,'r140'))?home:path.join(home,'release')
const read=f=>fs.readFileSync(path.join(__dirname,f)),valid=h=>typeof h==='string'&&/^[0-9a-f]{64}$/.test(h)
const basis='4c39f028163a53e1fb2c28abc64ac892a3e3c33ee9da7c6aaf5e8a54f8b0c319',buf=read('basis142.json')
ok.equal(sha(buf),basis)
const q=JSON.parse(buf),plans=new Map(q.plans.map(p=>[p.stage,p]))
const lock={}
for(const [k,h] of Object.entries(q.locks)){
 const dir=path.join(root,'r'+k),manifest=fs.readFileSync(path.join(dir,'SHA256SUMS'))
 ok.equal(sha(manifest),h)
 lock[k]=new Map()
 for(const line of manifest.toString('ascii').trimEnd().split(/\r?\n/)){
  const [hash,f]=line.split('  ')
  ok.equal(path.basename(f),f)
  ok.equal(sha(fs.readFileSync(path.join(dir,f))),hash)
  lock[k].set(f,hash)
 }
}
const old=require(path.join(root,'r140/check140.cjs'))
const keys=(x,arr)=>ok.deepEqual(Object.keys(x).sort(),arr.split(' ').sort())
const pos=n=>ok(Number.isSafeInteger(n)&&n>=1)
function size(x,n){ok(Array.isArray(x));ok.equal(x.length,n)}
function tags(k){
 const p=plans.get(k)
 ok(p)
 return p.groups.flatMap(([,,,width,names])=>names.map(t=>width?width+'/'+t:t))
}
function summarize(k,blocks,counters){
 const labels=tags(k),spec=plans.get(k).slots
 size(counters,labels.length)
 const unique=new Set(Object.values(spec).map(a=>a[0]))
 ok.deepEqual(new Set(Object.keys(blocks)),unique)
 const out={}
 let idx=0
 for(const tag of labels){
  const i=idx++,v=counters[i],[arm,,threads]=spec[tag],b=blocks[arm]
  pos(b)
  const cap=b*threads/32
  ok(Number.isInteger(cap)&&cap<=48&&b<=32)
  size(v,5);v.forEach(pos)
  const [e,a,t,r,w]=v.map(BigInt)
  ok(e>=a&&t===2139095040n&&r<=w,'basic range relationships')
  ok(w<=e*48n,'hardware warp limit')
  ok(w<=e*BigInt(cap),'per-kernel warp limit')
  ok(w<=a*BigInt(cap),'active-cycle warp limit')
  const d=out[tag]??={ranges:0,warps:cap,totals:[0,0,0,0,0],peak_E:i,peak_A:i,minimum_slack:i}
  d.ranges++
  for(let j=0;j<5;j++){d.totals[j]+=v[j];pos(d.totals[j])}
  const prev=j=>counters[j].map(BigInt)
  const x=prev(d.peak_A),y=prev(d.peak_E),z=prev(d.minimum_slack)
  if(x[4]*a<w*x[1])d.peak_A=i
  if(y[4]*e<w*y[0])d.peak_E=i
  if(z[1]*BigInt(cap)-z[4]>a*BigInt(cap)-w)d.minimum_slack=i
 }
 return out
}
function verify(v){
 keys(v,'stage blocks counts events summary source')
 const n=tags(v.stage).length
 size(v.events,n);v.events.forEach(pos)
 ok.deepEqual(v.summary,summarize(v.stage,v.blocks,v.counts))
 return n
}
function history(){
 const h=JSON.parse(read('history142.json'))
 keys(h,'version basis duration records')
 ok.deepEqual([h.version,h.basis,h.duration,h.records.map(x=>x.stage)],[142,basis,null,[65,71,78]])
 let total=0
 for(const item of h.records){
  const k=item.stage,file='capture'+(k===65?'':k)+'.json.gz'
  const b=fs.readFileSync(path.join(root,'r'+k,file))
  ok.equal(sha(b),lock[k].get(file));ok.equal(item.source,sha(b))
  const d=JSON.parse(gunzipSync(b)),p=plans.get(k)
  ok.deepEqual(item.blocks,k===78?d.capacity:d.device_capacity)
  const rows=d.rows.filter(x=>x.phase==='profiled')
  size(d.groups,p.records)
  ok.deepEqual(d.groups.flatMap((g,j)=>g===null?[]:[j]),p.profiles)
  size(rows,p.profiles.length*16)
  const events=[],counts=[]
  for(const [at,posn,idx,,ts] of p.groups){
   const g=d.groups[at]
   keys(g,'metrics manual passes dropped raw planned event_ns')
   ok.deepEqual([g.metrics,g.manual,g.passes,g.dropped],[q.metrics,true,1,0])
   size(g.planned,16);size(g.raw,16);size(g.event_ns,16)
   for(const [j,t] of ts.entries()){
    const r=rows[posn*16+j],name='x'+String(j).padStart(2,'0')+'_'+t+'_'+idx+'_'+j
    ok.deepEqual([r.index,r.slot,r.tag,r.event_ns,g.planned[j]],[idx,j,t,g.event_ns[j],name])
    const a=g.raw.filter(x=>x.name===name)
    size(a,1);keys(a[0],'name counters')
    counts.push(a[0].counters);events.push(r.event_ns)
   }
  }
  ok.deepEqual([item.counts,item.events],[counts,events])
  total+=verify(item)
 }
 ok.equal(total,576)
 return total
}
function check(v,origin){
 keys(v,'version basis records prior duration')
 const d=v.prior
 ok.deepEqual([v.version,v.basis,v.duration],[142,basis,null])
 old.check(d,origin)
 const link=new Map()
 if(d.family===137)link.set(137,d.legacy.source)
 else if(d.family===134){
  for(const z of d.legacy.records)if([106,'trial',113].includes(z.stage))link.set(z.stage,z.pair[0])
 }else for(const [n,h] of d.legacy)if([96,83].includes(n))link.set(n,h)
 ok(link.size>0)
 ok.deepEqual(v.records.map(x=>x.stage),[...link.keys()])
 let n=0
 for(const r of v.records){
  const k=r.stage
  n+=verify(r)
  ok.equal(r.source,link.get(k))
  ok(valid(r.source)||k===137&&origin==='synthetic'&&r.source===null)
  const obs=d.meters.find(x=>x.observation.stage===k).observation
  ok.deepEqual(r.events,obs.rows.slice(-r.events.length).map(x=>x[4]))
  if(k===137){
   ok.deepEqual(r.counts,d.legacy.counts.flat())
   ok.deepEqual(Object.fromEntries(Object.entries(r.summary).map(([t,x])=>[t,x.totals])),d.legacy.computed.totals)
  }
 }
 return n
}
if(require.main===module){
 ok.equal(process.argv.length,3)
 if(process.argv[2]==='--history')console.log('Historical ranges checked',history())
 else console.log('Local review, warp ranges',check(JSON.parse(fs.readFileSync(process.argv[2])),'local review'),'No duration result')
}
module.exports={history,check,verify,summarize,tags,plans,root}
