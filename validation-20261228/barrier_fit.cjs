'use strict'
// Independent pairwise check, including existence at the stated minimum.
// Times are integers, so bisection on the error allowance is exact.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib')
const crypto=require('node:crypto'),a=require('node:assert/strict')
const {fromRelease}=require('./schedule_effect.cjs')
const levels=[0,16,32,64,1024,16000,32000,64000,128000],ppm=[0,100,1000,2500,5000,7500,10000]
function minimum(works){
  let l=-1,h=0
  while(!works(h))h=2*h+1
  while(h-l>1){
    const m=Math.floor((l+h)/2)
    if(works(m))h=m
    else l=m
  }
  return h
}
function direct(group){
  let a=-Infinity,b=Infinity,c=-Infinity,d=Infinity
  for(const [x,s,e,y] of group){
    a=Math.max(a,x);b=Math.min(b,s);c=Math.max(c,e);d=Math.min(d,y)
  }
  return minimum(q=>a-q<=b+q&&c-q<=d+q&&a-q<d+q&&
    group.every(([,s,e])=>Math.max(s-q,a-q)<Math.min(e+q,d+q)))
}
function gcd(n,m){while(m)[n,m]=[m,n%m];return n}
function compare([n,d],[m,e]){
  const r=BigInt(n)*BigInt(e)-BigInt(m)*BigInt(d)
  return r<0n?-1:r>0n?1:0
}
function shifted(group,k){
  let excess=0,ratio=[0,1],minSpan=1
  for(const r of group){
    const x=r[k+2]-r[k+1]
    minSpan=Math.max(minSpan,x)
    for(const s of group){
      const y=s[k+3]-s[k]
      if(x-y>excess)excess=x-y
      if(k===0&&x>y&&compare([x-y,x+y],ratio)>0)ratio=[x-y,x+y]
    }
  }
  const p=minimum(m=>excess<=4*m)
  // Explicit simultaneous construction, choosing the first instant as zero.
  const length=Math.max(1,minSpan-2*p)
  for(const r of group){
    const [x,s,e,y]=r.slice(k,k+4)
    a(x<=s&&s<e&&e<=y)
    const offset=Math.max(-s-p,length-y-p)
    a(x-p+offset<=0&&s+p+offset>=0&&e-p+offset<=length&&y+p+offset>=length)
    a(Math.max(0,s-p+offset)<Math.min(length,e+p+offset))
  }
  const g=gcd(...ratio)
  return [p,ratio.map(x=>x/g)]
}
function count(values,tests){return tests.map(x=>values.filter(y=>y>x).length)}
function batch(d,w){
  const n=8160/w,buf=z.inflateSync(Buffer.from(d.data,'base64'))
  a.equal(buf.length,n+8160*32)
  a.equal(crypto.createHash('sha256').update(buf).digest('hex'),d.sha)
  a(d.unresolved===0&&d.split===0)
  const fixed=[],movable=[],cycles=[],fractions=ppm.map(x=>[x,1000000]),above=ppm.map(()=>0)
  let best=[0,1]
  for(let i=0;i<n;i++){
    const group=[]
    for(let j=w-1;j>=0;j--){
      const v=[]
      for(let k=0;k<8;k++){
        let value=0
        for(let m=0;m<4;m++)value+=buf[n+i*w+j+8160*(4*k+m)]*256**m
        v.push(value)
      }
      group.push(v)
    }
    const [p,f]=shifted(group,0)
    const [q]=shifted(group,4)
    const r=direct(group)
    a(p<=r)
    fixed.push(r);movable.push(p);cycles.push(q)
    if(compare(f,best)>0)best=f
    fractions.forEach((x,i)=>{if(compare(f,x)>0)above[i]++})
  }
  return {blocks:n,common_ns:Math.max(...fixed),with_shift_ns:Math.max(...movable),
    with_shift_cycles:Math.max(...cycles),bad_cycles:cycles.filter(Boolean).length,
    bad_both:movable.filter((x,i)=>x&&cycles[i]).length,
    common_above:count(fixed,levels),shift_above:count(movable,levels),
    rate_above:above,rate:best}
}
function merge(rows){
  a.equal(rows.length,48)
  const result={per_launch:rows,affected:rows.filter(x=>x.with_shift_ns>0).length}
  for(const k of ['blocks','bad_cycles','bad_both'])result[k]=rows.reduce((t,v)=>t+v[k],0)
  for(const k of ['common_above','shift_above','rate_above'])
    result[k]=rows[0][k].map((_,i)=>rows.reduce((t,v)=>t+v[k][i],0))
  for(const k of ['common_ns','with_shift_ns','with_shift_cycles']){
    const a=rows.map(x=>x[k]).sort((x,y)=>x-y)
    result[k]=[a[0],a[23],a[24],a[47]]
  }
  const rates=rows.map(x=>x.rate).sort(compare)
  return {...result,rate_low_high:[rates[0],rates[47]]}
}
function replay(dir){
  const [data,proof]=fromRelease(dir)
  a(data.complete&&proof.timing_eligible&&data.rows.length===600)
  const by_tag={}
  for(const tag of ['b2','b4']){
    const parts=data.rows.slice(24).filter(q=>q.tag===tag).map(r=>{
      a(r.mode===3&&r.phase==='measure'&&r.warps===Number(tag[1]))
      return batch(r.markers,r.warps)
    })
    by_tag[tag]=merge(parts)
  }
  return {schema:'shared-barrier-span-1',capture:proof.source,levels_ns:levels,ppm,by_tag,
    assumption:'two shared instants inside the two recorded brackets',
    measured_wait_ns:null,new_device_runs:0,throughput:null}
}
if(require.main===module){
  a.equal(process.argv.length,3)
  const answer=replay(process.argv[2])
  a.deepEqual(answer,JSON.parse(fs.readFileSync(path.join(__dirname,'barrier_fit.json'))))
  console.log('Independent barrier replay',Object.values(answer.by_tag).map(x=>[x.blocks,x.shift_above[0],x.bad_both]))
}
module.exports={shifted,direct,replay}
