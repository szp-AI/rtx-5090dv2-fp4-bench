'use strict'
// Reverse archive reconstruction, elementary time cells, and residual min-cost flow.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const z=require('node:zlib'),crypto=require('node:crypto'),source=require('./schedule_effect.cjs')
const levels=[0,32,128,1024,16000,64000,81920,131072]
function sortKey(a,b){
  for(let j=0;j<a.length;j++)if(a[j]!==b[j])return a[j]-b[j]
  return 0
}
function tuples(m){return Array.from(m,([k,n])=>[...k.split('/').map(Number),n]).sort(sortKey)}
function add(m,key,x){const id=key.join('/');m.set(id,(m.get(id)||0)+x)}
function flow(a,c,pad){
  const n=a.length,source=2*n,sink=source+1,d=2*n+2
  const graph=Array.from({length:d},()=>[])
  function arc(u,v,cost){
    const i=graph[u].length,j=graph[v].length
    graph[u].push({v,cost,stock:1,next:j})
    graph[v].push({v:u,cost:-cost,stock:0,next:i})
  }
  for(let i=0;i<n;i++){
    arc(source,i,0);arc(n+i,sink,0)
    for(let j=0;j<n;j++){
      if(a[i].hi>a[j].lo||a[i].end-pad>a[j].lo||a[j].start+pad<a[i].hi||
         a[i].end-a[j].start>2*pad)continue
      arc(i,n+j,Math.max(0,a[i].end-a[j].start))
    }
  }
  let cost=0
  for(let count=0;count<n-c;count++){
    const dist=Array(d).fill(Infinity),pred=Array(d),pending=Array(d).fill(false)
    const q=[source]
    dist[source]=0;pending[source]=true
    for(let head=0;head<q.length;head++){
      const u=q[head]
      pending[u]=false
      graph[u].forEach((e,i)=>{
        const cand=dist[u]+e.cost
        if(!e.stock||dist[e.v]<=cand)return
        dist[e.v]=cand;pred[e.v]=[u,i]
        if(!pending[e.v]){q.push(e.v);pending[e.v]=true}
      })
    }
    assert(Number.isSafeInteger(dist[sink]))
    cost+=dist[sink]
    for(let v=sink;v!==source;){
      const [u,i]=pred[v],e=graph[u][i]
      assert(e.v===v&&e.stock===1)
      e.stock=0;graph[v][e.next].stock=1
      v=u
    }
  }
  return cost
}
function maximum(segments){
  // The (c+1)-th starting time must follow the first ending time, and so on.
  const starts=segments.map(p=>p[0]).sort((x,y)=>x-y),ends=segments.map(p=>p[1]).sort((x,y)=>x-y)
  let max=0,k=0
  for(let i=0;i<starts.length;i++){
    while(k<ends.length&&ends[k]<=starts[i])k++
    max=Math.max(max,i-k+1)
  }
  return max
}
function minRadius(a,c){
  let low=-1,high=0
  const ok=r=>maximum(a.map(v=>[Math.min(v.lo,v.start+r),Math.max(v.hi,v.end-r)]))<=c
  while(!ok(high)){high=2*high+1;assert(high<2**34)}
  while(high-low>1){
    const k=Math.floor((high+low)/2)
    if(ok(k))high=k
    else low=k
  }
  return high
}
function test(blocks,c,inner,stats,row){
  const warp=[],a=[]
  for(const g of blocks){
    const s=g.map(r=>r[inner]),e=g.map(r=>r[3-inner])
    const item={start:Math.min(...s),end:Math.max(...e),lo:Math.max(...s),hi:Math.min(...e)}
    assert(item.lo<item.hi)
    a.push(item)
    s.forEach((x,i)=>warp.push([x,e[i]]))
  }
  const p=maximum(a.map(v=>[v.start,v.end])),r=maximum(a.map(v=>[v.lo,v.hi])),w=maximum(warp)
  add(stats.peaks,[p,r,w],1)
  if(p<=c)return
  const t=Array.from(new Set(warp.flat())).sort((a,b)=>a-b)
  let over=0,area=0,stretch=0
  for(let i=1;i<t.length;i++){
    const x=t[i-1],dt=t[i]-x
    const active=a.filter(v=>v.start<=x&&v.end>x)
    if(active.length<=c)continue
    const complete=active.filter(v=>v.lo<=x&&v.hi>x).length
    const partial=warp.filter(([u,y])=>u<=x&&y>x).length
    add(stats.simultaneous,[active.length,complete,partial],dt)
    over+=dt;area+=dt*(active.length-c)
    const last=active.map(v=>v.end).sort((a,b)=>b-a)[c]
    stretch=Math.max(stretch,last-x)
  }
  const radius=minRadius(a,c)
  const cost=flow(a,c,1e10),tied=flow(a,c,radius)
  assert(cost>=area&&tied>=cost&&stretch>0&&stretch<=2*radius)
  stats.cases.push([row,p,over,area,stretch,cost,tied,radius])
}
function decode(m,w){
  const n=8160/w
  const a=z.inflateSync(Buffer.from(m.data,'base64'))
  assert(a.length===n+32*8160&&m.size===a.length&&m.split===0&&m.unresolved===0)
  assert.equal(crypto.createHash('sha256').update(a).digest('hex'),m.sha)
  const bins=Array.from({length:170},()=>[])
  let earliest=Infinity,latest=-1
  for(let b=0;b<n;b++){
    const block=[]
    for(let i=0;i<w;i++){
      const row=[]
      for(let k=0;k<4;k++){
        let x=0
        for(let q=3;q>=0;q--)x=x*256+a[n+(k*4+q)*8160+b*w+i]
        row.push(x)
      }
      assert(row[0]<=row[1]&&row[1]<row[2]&&row[2]<=row[3])
      earliest=Math.min(earliest,row[0]);latest=Math.max(latest,row[3])
      block.push(row)
    }
    bins[a[b]].push(block)
  }
  assert(earliest===0&&latest===m.span_ns&&bins.every(b=>b.length>0))
  return bins
}
function build(dir){
  const [data,v]=source.fromRelease(dir)
  assert(data.complete&&data.rows.length===600)
  const by_tag={}
  for(const tag of ['b4','b2','t4','t2']){
    const width=Number(tag[1]),cap=data.probe_capacity.paired[width]
    assert.equal(width*cap,12)
    const slow=new Set()
    let batches=0
    const sets=[0,1].map(()=>({peaks:new Map(),simultaneous:new Map(),cases:[]}))
    for(let k=599;k>=24;k--){
      const r=data.rows[k]
      if(r.tag!==tag)continue
      batches++
      assert(r.warps===width&&r.phase==='measure'&&r.mode===(tag[0]==='t'?2:3))
      if(r.wall_ns>127000000)slow.add(k)
      for(const g of decode(r.markers,width))sets.forEach((s,i)=>test(g,cap,i,s,k))
    }
    assert.equal(batches,48)
    by_tag[tag]={}
    sets.forEach((s,i)=>{
      const cases=s.cases.sort(sortKey),idx=new Set(cases.map(x=>x[0]))
      by_tag[tag][i?'inner':'outer']={batches,cap,panels:170*batches,slow:slow.size,
        affected:idx.size,slow_with_conflict:[...slow].filter(v=>idx.has(v)).length,
        peaks:tuples(s.peaks),simultaneous:tuples(s.simultaneous),cases,
        totals:[2,3,5,6].map(k=>cases.reduce((t,v)=>t+v[k],0)),
        free:levels.map(p=>cases.filter(v=>v[4]>2*p).length),
        keep_core:levels.map(p=>cases.filter(v=>v[7]>p).length)}
    })
  }
  return {schema:'block-spans-1',source:v.source,cuts:levels,by_tag,device_runs_added:0,
    columns:'row peak elapsed area intersection trim capped radius'.split(' '),residency:null,throughput:null}
}
assert.equal(process.argv.length,3)
const result=build(process.argv[2])
assert.deepEqual(JSON.parse(fs.readFileSync(path.join(__dirname,'block_span.json'))),result)
console.log('R75 block clipping, residual flow',result.by_tag.t2.inner.totals,result.by_tag.t4.inner.totals)
