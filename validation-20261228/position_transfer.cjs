'use strict'
// Match via plain timings and global slot ordinals. Keep all paired ratios in integer units.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),assert=require('node:assert/strict')
const cy=require('./cycle_budget.cjs')
const modes=['I','M','P','S','W']
function match(file){
  const {all,plain}=cy.read(file)
  const p=JSON.parse(z.gunzipSync(fs.readFileSync(file)))
  const groups=new Map()
  for(const row of plain){
    const key=row.tag+'-'+row.index
    if(!groups.has(key))groups.set(key,[])
    const sample={plain:{event:BigInt(row.event_ns),wall:BigInt(row.wall_ns)}}
    for(const v of all){
      if(v.implementation!==row.tag||v.input!==row.index||v.slot!==row.slot)continue
      const g=p.groups[Math.floor(v.i/16)],c=g.raw[v.slot].counters
      assert.ok(Number.isSafeInteger(2*c[3])&&Number.isSafeInteger(2*c[4])&&!(v.mode in sample))
      sample[v.mode]={event:v.event,wall:v.wall,A:v.a,E:v.e,R:BigInt(2*c[3]),X:BigInt(2*c[4])}
    }
    assert.equal(Object.keys(sample).length,6)
    groups.get(key).push(sample)
  }
  assert.equal(groups.size,24)
  return Array.from(groups.values())
}
function describe(rows,mode,k){
  const data={},sums=[0n,0n]
  const add=(name,v)=>{data[name]??=[];data[name].push(v)}
  for(const group of rows){
    assert.equal(group.length,4)
    for(const x of mode){
      // Split using pairwise ranks, without sharing the Python sort.
      const slow=group.filter(row=>group.filter(q=>q[x][k]<row[x][k]).length>=2)
      const fast=group.filter(row=>!slow.includes(row))
      assert.equal(slow.length,2)
      const ratio=(field,which=x)=>[slow,fast].map(q=>q[0][which][field]+q[1][which][field])
      const [ds,df]=ratio(k),[as,af]=ratio('A'),[es,ef]=ratio('E')
      assert.ok(ds>df)
      add('duration',[ds,df])
      add('elapsed_cycles',[es,ef])
      add('cycles_per_ns',[es*df,ef*ds])
      add('activity',[as*ef,af*es])
      add('tensor_per_active',[af,as])
      add('eligible_per_tensor',ratio('R'))
      add('same_plain',ratio(k,'plain'))
      for(const y of modes)if(y!==x)add('other_modes',ratio(k,y))
      if(mode.length===1){
        const w=ratio('X')
        add('specific_per_tensor',w)
        sums[0]+=w[0];sums[1]+=w[1]
      }
    }
  }
  function pct(x,y){return 100*Number(x-y)/Number(y)}
  const result={}
  for(const [name,a] of Object.entries(data)){
    a.sort(([x,y],[u,v])=>Number(x*v-y*u))
    const n=a.length,[x,y]=a[n/2-1],[u,v]=a[n/2]
    result[name]={n,up:a.filter(([p,q])=>p>q).length,down:a.filter(([p,q])=>p<q).length,median_pct:pct(x*v+y*u,2n*y*v)}
  }
  if(mode.length===1)result.pooled_specific_pct=pct(...sums)
  return result
}
function report(file){
  const x=match(file)
  const d={format:'R65/paired-position-replay/1',source:require('node:crypto').createHash('sha256').update(fs.readFileSync(file)).digest('hex'),
    causality:null,clocks:{}}
  for(const k of ['event','wall'])d.clocks[k]={combined:describe(x,modes,k),modes:Object.fromEntries(modes.map(v=>[v,describe(x,[v],k)]))}
  return d
}
if(require.main===module){
  const q=report(process.argv[2])
  if(!process.argv.includes('--preview'))cy.check(q,JSON.parse(fs.readFileSync(path.join(__dirname,'position_transfer.json'))))
  console.log(q.clocks.event.combined,q.clocks.event.modes.M.specific_per_tensor,q.clocks.event.modes.I.pooled_specific_pct)
}
module.exports={match,describe,report}

