'use strict'
// Offline reconstruction of a post-test exposure from numeric records.
const fs=require('node:fs'),assert=require('node:assert/strict')
const path=require('node:path'),zlib=require('node:zlib')
function one(log,rows,origin,epoch,from,width){
  let clean=0,net=0,stale=0,invalid=0,errors=0,span=0,seconds=0,area=0
  const left=from-epoch,right=left+width
  assert.ok(left>=log.parts[0].reports[0][0]&&right<=log.parts.at(-1).reports.at(-1)[0])
  const overlap=(a,b)=>Math.max(0,Math.min(b,right)-Math.max(a,left))
  for(const p of log.parts){
    span+=overlap(p.first,p.last)
    let ack=0
    for(const [t,k] of p.outcomes){
      if(k==='ok')ack++
      if(t<=left||t>right)continue
      if(k==='ok'){
        net++
        if(ack<=p.reports.at(-1)[2])clean++
      }else if(k==='stale')stale++
      else if(k==='invalid')invalid++
      else if(k==='closed'||k==='error')errors++
      else throw Error('unrecognized')
    }
    for(let i=1;i<p.reports.length;i++){
      const [time,rate]=p.reports[i]
      if(rate==null)continue
      const n=overlap(p.reports[i-1][0],time)
      seconds+=n;area+=rate*n
    }
  }
  const pair=t=>{
    const target=BigInt(t)*1000000000n-origin
    let a=-1,b=-1
    for(let i=0;i<rows.length;i++){
      const v=rows[i]
      if(BigInt(v[15])<target-50000000n)a=i
      if(b===-1&&BigInt(v[15]-v[3]+v[1])>target+50000000n)b=i
    }
    assert.ok(a>=0&&b>a&&rows[b][15]-rows[a][15]<4e9&&rows[b][2]-rows[a][1]<4e9)
    for(let j=a;j<b;j++)assert.equal(cut(j),false)
    return [a,b]
  }
  function cut(j){
    const x=rows[j],y=rows[j+1]
    return y[15]<=x[15]||Math.abs((y[15]-x[15])-(y[3]-x[3]))>5e7
  }
  const [a,b]=pair(from),[c,d]=pair(from+width)
  assert.ok(b<c)
  let over=0,missing=0,changes=0,temp=0,avg=0,peak=0,gap=0,util=0,flags=0
  for(let j=a;j<=d;j++){
    const v=rows[j]
    if(v[5]!==400000||v[6]!==400000)over++
    temp=Math.max(temp,v[10]);avg=Math.max(avg,v[7]);peak=Math.max(peak,v[8])
    if(v[11]>=90){util++;if(v[14]&4)flags++}
    if(j>a){
      gap=Math.max(gap,v[2]-rows[j-1][1]);missing+=v[0]-rows[j-1][0]-1
      if(cut(j-1))changes++
    }
  }
  return {accepted:net,confirmed:clean,unconfirmed:net-clean,stale,invalid,errors,session_gap_s:width-span,
    meter_seconds:seconds,area_tenths:area,seconds:width,energy_mJ:[rows[c][4]-rows[b][4],rows[d][4]-rows[a][4]],
    elapsed_ns:[rows[c][1]-rows[b][2],rows[d][2]-rows[a][1]],limit_deviations:over,missing,samples:d-a+1,
    clock_cuts:changes,peak_C:temp,peak_average_mW:avg,peak_instant_mW:peak,max_gap_ns:gap,util90:util,flags90:flags}
}
function full(log,rows,origin,epoch,planned,count){
  const from=Number((origin+999999999n)/1000000000n)+5
  assert.ok(count<=planned&&count>=1&&planned<=23&&log.unit===2**53)
  const run=(i,n)=>one(log,rows,origin,epoch,from+3600*i,3600*n)
  return {format:'bounded-observation/private-return-1',work:2**53,planned_hours:planned,qualified:null,
    total:run(0,count),hours:Array.from({length:count},(_,i)=>run(i,1))}
}
function check(folder,count){
  const read=n=>fs.readFileSync(path.join(folder,n))
  const plan=JSON.parse(read('plan.json')),origin=BigInt(read('meter/method.json').toString().match(/"utc_origin_ns"\s*:\s*(\d+)/)[1])
  const log=JSON.parse(zlib.gunzipSync(read('mining-'+count+'.json.gz')))
  const csv=read('meter/power.csv').toString().split('\n').slice(1,-1)
  const rows=csv.map(line=>line.split(',').map(Number))
  assert.ok(rows.length>2&&rows.every((x,i)=>x.length===16&&x.every(Number.isSafeInteger)&&
     (!i||(rows[i-1][0]<x[0]&&rows[i-1][4]<=x[4]))))
  const d=full(log,rows,origin,plan.epoch,plan.hours,count)
  assert.deepEqual(d,JSON.parse(read('return-'+count+'.json')))
  const x=d.total
  console.log('Recomputed observed hours, local receipts, TH/s and sampled limit changes',count,x.confirmed,
      x.confirmed*2**53/1e12/x.seconds,x.limit_deviations)
}
if(require.main===module){
  if(process.argv[2]==='--fixtures'){
    const cases=JSON.parse(fs.readFileSync(0,'utf8'))
    for(const [log,rows,origin,epoch,planned,n,result] of cases)assert.deepEqual(full(log,rows,BigInt(origin),epoch,planned,n),result)
    console.log('Private exposure test cases',cases.length)
  }else check(process.argv[2],Number(process.argv[3]))
}
module.exports={one,full}

