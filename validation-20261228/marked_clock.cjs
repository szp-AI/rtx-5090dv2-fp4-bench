'use strict'
// Independent clock screen. Run on the same audited input as marked_clock.py.
const fs=require('node:fs'),z=require('node:zlib'),crypto=require('node:crypto')
const assert=require('node:assert/strict'),{offsets}=require('./shift_set.cjs')
const hash=b=>crypto.createHash('sha256').update(b).digest('hex')
const canon=v=>Array.isArray(v)?v.map(canon):
  v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canon(v[k])])):v
const encode=v=>JSON.stringify(canon(v))
const W=8160,U=1048576,M=W*U
const R103='3b181551c89442ae626978392a3c231d878f7ca546f8771e0824d1c5dee49d05'
const int=Number.isSafeInteger
function readMarkers(d){
  const n=W*32+W/2
  assert(d.size===n&&d.data.length<2*n)
  const src=Buffer.from(d.data,'base64')
  assert.equal(src.toString('base64'),d.data)
  const q=z.inflateSync(src,{maxOutputLength:n,info:true}),b=q.buffer
  assert(q.engine.bytesWritten===src.length && b.length===n && hash(b)===d.sha)
  const a=[]
  let lo=Infinity,hi=-1
  for(let i=0;i<W;i++){
    const times=[]
    for(let j=0;j<4;j++){
      let x=0
      for(let k=3;k>=0;k--)x=x*256+b[W/2+(j*4+k)*W+i]
      times.push(x)
    }
    lo=Math.min(lo,times[0]);hi=Math.max(hi,times[3]);a.push(times)
  }
  assert(lo===0&&hi===d.span_ns)
  return a
}
function relaxation(rows,t,v,sync,inner,limit){
  let first=0
  const parts=[]
  for(let i=0;i<rows.length;i++){
    const [x,s,e,y]=rows[i],peer=rows[i^1]
    const a=sync?Math.max(s,peer[0]):s,b=sync?Math.min(e,peer[3]):e
    parts.push([a,b])
    if(sync)first=Math.max(first,Math.ceil((x-peer[1])/2),Math.ceil((e-peer[3])/2))
    first=Math.max(first,Math.floor((a-b)/2)+1)
  }
  const make=joint_ns=>({order_only_ns:first,joint_ns})
  if(first===0&&inner.ranges?.length)return make(0)
  const feasible=p=>{
    const r=offsets(parts.map(([s,e])=>[s-p,e+p]),t,v,U,limit).ranges
    return r===null?null:r.length!==0
  }
  let lo=first-1,hi=first
  for(;;){
    const ok=feasible(hi)
    if(ok===null)return make(null)
    if(ok)break
    lo=hi
    hi=2*hi+1
    assert(hi<2**46)
  }
  while(hi>lo+1){
    const m=Math.floor((lo+hi)/2),ok=feasible(m)
    if(ok===null)return make(null)
    if(ok)hi=m
    else lo=m
  }
  return make(hi)
}
function screen(tag,rows,t,v,prior=true,limit=8191){
  assert((tag==='b2'||tag==='t2')&&rows.length===W&&typeof prior==='boolean')
  assert(t[0]===0&&rows.some(r=>r[0]===0))
  const bounds=[[],[]],checks=[0,1].map(()=>({above32:0,worst_ns:0}))
  rows.forEach((r,j)=>{
    assert(r.length===4&&r.every(int)&&0<=r[0]&&r[0]<=r[1]&&r[1]<r[2]&&r[2]<=r[3])
    bounds.forEach((w,k)=>w.push([r[k],r[3-k]]))
    if(j%2===0||tag!=='b2')return
    const a=rows[j-1]
    for(let i=0;i<4;i+=2){
      const inv=Math.max(a[i]-r[i+1],r[i]-a[i+1],0)
      if(inv>32)checks[i/2].above32++
      checks[i/2].worst_ns=Math.max(checks[i/2].worst_ns,inv)
    }
  })
  const [outer,inner]=bounds.map(b=>offsets(b,t,v,U,limit))
  if(outer.ranges&&inner.ranges)for(const [x,y] of inner.ranges){
    assert(outer.ranges.some(([a,b])=>a<=x&&y<=b))
  }
  const barrier=tag==='b2'?checks:null,withhold=[]
  if(!prior)withhold.push('previous_screen')
  if(barrier?.some(x=>x.above32))withhold.push('barrier_order')
  const joint_possible=withhold.length?false:(inner.ranges===null?null:inner.ranges.length>0)
  const correction=relaxation(rows,t,v,tag==='b2',inner,limit)
  if(!outer.single_map)withhold.push('outer_'+outer.state)
  if(!inner.single_map)withhold.push('inner_'+inner.state)
  return {inner,outer,barrier,withhold,joint_possible,relaxation:correction,fixed_map_eligible:withhold.length===0}
}
function audit(blob,parents,fixture){
  const d=JSON.parse(z.gunzipSync(blob)),{legacy:g,revised:f}=parents
  assert(d.complete===true&&(fixture?d.fixture===true:!Object.hasOwn(d,'fixture')))
  assert.equal(f.parent,R103)
  assert.equal(g.sha256,hash(blob));assert.equal(f.source,g.sha256)
  assert.equal(f.legacy_digest,g.summary_hash);assert.equal(hash(encode(g.series)),g.summary_hash)
  assert(typeof g.timing_usable==='boolean'&&g.timing_usable===f.timing_usable)
  assert(d.rows.length===296&&f.preserved_events===296&&d.profiles.length===96&&
    f.checks.length===96&&g.series.length===96&&g.verified_pm===96&&g.marked===48)
  const modes=['u2','s2','t2','b2'],counts=[0,0,0,0],marked=[]
  let pm_unchanged=0,events_ns=0
  for(const r of d.rows){
    assert(int(r.event_ns)&&r.event_ns>0&&r.errors===0&&r.boundaries===true)
    events_ns+=r.event_ns;assert(int(events_ns))
  }
  d.profiles.forEach((p,i)=>{
    const k=3*i+9,r=d.rows[k],old=g.series[i],rev=f.checks[i],tag=p.tag
    assert(p.ordinal===k&&rev.ordinal===k&&[rev,old,...d.rows.slice(k-1,k+2)].every(x=>x.tag===tag))
    assert([rev,old,r].every(x=>x.event_ns===p.event_ns)&&r.phase==='pm')
    const id=modes.indexOf(tag)
    assert(id>=0&&id===r.mode&&r.warps===2)
    counts[id]++
    assert(p.initial[2]===0&&p.reason===2&&p.overflow===0&&int(p.period)&&p.period>=160000&&p.period<=512000)
    const t=[0],v=[]
    let total=0,a=-1,b=-1
    for(const row of p.grid){
      assert(row.length===5&&int(row[0])&&Math.abs(row[0]-p.period)<=128&&int(row[3])&&row[3]>=0)
      if(row[3]){if(a<0)a=v.length;b=v.length}
      t.push(t.at(-1)+row[0]);v.push(row[3]);total+=row[3]
      assert(total<=M)
    }
    assert(v.length>=63&&v.length<1536&&total===M&&old.exact===true&&old.total[2]===M&&
           old.elapsed===t.at(-1)&&old.bins===v.length&&a>=0&&b>a)
    const m=r.markers,isMarked=id>1
    assert((m!==null)===isMarked&&(old.alignment!==null)===isMarked)
    const required=t[b]-t[a+1],allow=required<=r.wall_ns&&required<=r.event_ns&&(!isMarked||required<=m.span_ns)
    const prev=isMarked&&allow&&old.alignment.allocation!==null
    assert(required===rev.bounds.required_ns&&allow===rev.pm_usable&&prev===rev.marker_usable)
    if(allow)pm_unchanged++
    if(!isMarked)return
    const extra=screen(tag,readMarkers(m),t,v,prev)
    assert.deepEqual(extra.outer.prefix,old.alignment.open_ns)
    assert.equal(extra.outer.single_map,old.alignment.allocation!==null)
    marked.push({tag,ordinal:k,event_ns:r.event_ns,previous:prev,...extra})
  })
  assert(counts.every(n=>n===24)&&pm_unchanged===f.permitted_pm&&marked.length===48)
  return {schema:'marked-clock-audit-1',fixture,parent:hash(blob),events:d.rows.length,events_ns,
    previous:marked.filter(x=>x.previous).length,fixed_map_eligible:marked.filter(x=>x.fixed_map_eligible).length,
    joint_possible:marked.filter(x=>x.joint_possible).length,undecided:marked.filter(x=>x.joint_possible===null).length,
    pm_unchanged,marked,parent_timing_usable:g.timing_usable,throughput:null,qualified:false}
}
function compareR110(info,latest){
  if(latest===undefined)return
  assert.equal(latest.parent,'08dfefbbfe8d6b6b816b7ae94f7fdca0f4e29a6ee539fd939726ebeccda28841')
  assert(latest.source===info.parent&&latest.preserved_events===info.events&&
         latest.permitted_pm===info.pm_unchanged&&latest.checks.length===148)
  const selected=latest.checks.filter(x=>x.phase==='pm')
  assert.equal(selected.length,info.marked.length)
  info.marked.forEach((x,i)=>{
    const y=selected[i]
    assert(y.tag===x.tag&&y.ordinal===x.ordinal&&y.prior===x.previous)
    assert.equal(x.barrier===null?null:x.barrier.some(k=>k.above32),y.reversal)
    for(const key of ['outer','inner']){
      const adj=y.shifts[key],fit=x[key]
      assert.deepEqual(adj.prefix_ns,fit.prefix)
      if(fit.ranges===null)continue
      assert.deepEqual(adj.open_ns,fit.ranges)
      assert.equal(adj.width_ns,fit.ranges.reduce((sum,[a,b])=>sum+b-a,0))
    }
    if(x.joint_possible!==null)assert.equal(x.joint_possible,y.joint_eligible)
  })
}
module.exports={screen,audit,readMarkers,encode,compareR110}
if(require.main===module){
  const args=process.argv.slice(2),fixture=args[0]==='--fixture'
  assert(fixture?args.length===1:args.length===2&&args[0]==='--trace')
  const q=JSON.parse(fs.readFileSync(0))
  if(fixture)assert.equal(q.fixture,true)
  else assert.deepEqual(Object.keys(q).sort().filter(x=>x!=='result'),['legacy','revised'])
  const blob=fixture?Buffer.from(q.source,'base64'):fs.readFileSync(args[1])
  const answer=audit(blob,q,fixture)
  compareR110(answer,q.result)
  if(fixture&&Object.hasOwn(q,'small')){
    assert.equal(q.small.length,3396)
    for(const [parts,t,v,unit,want] of q.small){
      const out=offsets(parts,t,v,unit)
      assert.deepEqual(out.ranges,want.open_ns)
      assert.deepEqual(out.prefix,want.prefix_ns)
      assert.equal(out.ranges.reduce((k,[a,b])=>k+b-a,0),want.width_ns)
    }
    answer.parent_cases=q.small.length
  }
  console.log(encode(answer))
}
