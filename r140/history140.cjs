'use strict'
// Replay committed receipts without relying on the recorded verdicts.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),gz=require('node:zlib')
const ok=require('node:assert/strict'),tools=require('./check140.cjs')
const home=path.dirname(__dirname),base=fs.existsSync(path.join(home,'r137'))?home:path.join(home,'release')
const {compare}=require(path.join(base,'r64/power_interval.cjs'))
const hash=b=>crypto.createHash('sha256').update(b).digest('hex')
const read=(...p)=>fs.readFileSync(path.join(...p))
const gun=b=>JSON.parse(gz.gunzipSync(b,{maxOutputLength:80*1024*1024}))
function legacy(d,source,file){
 const timed=[70,73,74].includes(source),parts=source===74?[d.segment]:d.segments
 ok(d.complete===true&&d.seen===true&&d.final_check===true&&d.after_release===true)
 const cp=d.checkpoints
 const vec=(z,fields)=>fields.map(f=>{
    if(f!=='W')return z[f]
    const n=Math.round(z.W*1000);ok.equal(n/1000,z.W);return n
 })
 const retries=d.rechecks.map(([i,t,n,p,q])=>[i,t,n,vec(p,tools.retry),vec(q,tools.retry)])
 const polls=d.samples.map(v=>vec(v,tools.poll))
 const rows=timed?parts.flatMap(p=>p.rows):d.rows
 const spans=timed?rows:rows.map(r=>[r.include_start,r.begin_ns,r.end_ns,r.checked_ns])
 const ss=tools.series({polls,retries,rows:spans,end:d.end_ns})
 let prev=0,cursor=0,next=0,mark=0
 function step(force,lo,hi){
    const [a,index]=cp[next++]
    ok(Number.isSafeInteger(a)&&a>=lo&&a>=prev)
    if(force||a-mark>=205000000){
       ok.equal(index,cursor)
       const p=ss[cursor++]
       ok.equal(p.start_ns,a)
       mark=a;prev=p.sample_ns
    }else{
       ok.equal(index,-1);prev=a
    }
    ok(prev<=hi)
 }
 let first,finish
 if(!timed){
    first=rows[0].include_start
    for(let i=0;i<13;i++)step(true,0,first)
    for(const r of rows){
       step(false,r.include_start,r.begin_ns)
       step(false,r.end_ns,r.checked_ns)
    }
    finish=rows.at(-1).checked_ns
 }else{
    first=parts[source===74?0:4].start_ns
    finish=0
    for(let i=0;i<12;i++)step(true,0,parts[0].start_ns)
    for(const p of parts){
       step(true,finish,p.start_ns)
       let lower=p.boot_ns
       for(const [j,r] of p.rows.entries()){
          if(source===74&&j%16===0)lower=p.decisions[j>>4]
          step(false,lower,r[0])
          if(j>=3)ok(prev<=p.rows[j-3][5])
          lower=r[3]
       }
       finish=p.end_ns
       step(true,p.close_ns,finish)
    }
 }
 for(let i=0;i<2;i++)step(true,finish,d.end_ns)
 ok.equal(cursor,ss.length);ok.equal(next,cp.length)
 const gaps=[]
 for(let i=12;i+2<ss.length;i++)gaps.push(ss[i+1].e1_ns-ss[i].e0_ns)
 const high=Math.max(...gaps)
 const pwr=ss.concat(d.rechecks.map(a=>a[3]))
 return {source,file,checkpoints:next,polls:cursor,retries:d.rechecks.length,idle12_ns:ss[11].start_ns,
      active_max_gap_ns:high,active_peak_index:12+gaps.indexOf(high),gaps_over_s:gaps.filter(n=>n>1e9).length,
      within:ss.filter(s=>s.start_ns>=first&&s.sample_ns<=finish).length,
      peak_C:Math.max(...pwr.map(z=>z.C)),max_mW:Math.max(...pwr.map(z=>Math.round(z.W*1000))),
      window_ns:finish-first,energy:compare(ss,first,finish)}
}
function run(){
 const raw=read(__dirname,'history140.json')
 ok.equal(hash(raw),'3d7868263d942bd2cb3ca52f8c3e5c8110f6d6f7bf32c759f9add32c630dc1f3')
 const doc=JSON.parse(raw),pins=JSON.parse(read(base,'r137','history137.json')).pins
 ok.deepEqual(doc.pins,pins)
 const checks=[]
 for(const [key,seal] of Object.entries(pins)){
    const n=Number(key),dir=path.join(base,'r'+key),index=read(dir,'SHA256SUMS')
    ok.equal(hash(index),seal)
    const names=[]
    for(const line of index.toString('ascii').trimEnd().split(/\r?\n/)){
       if(!line.endsWith('.json.gz'))continue
       const [h,name]=line.split('  ')
       ok.equal(path.basename(name),name)
       const b=read(dir,name)
       ok.equal(hash(b),h)
       names.push([name,gun(b)])
    }
    names.sort(([a],[b])=>a<b?-1:a>b?1:0)
    if(n!==74){
       for(const [f,record] of names)checks.push(legacy(record,n,f))
    }else for(const mode of ['pilot','duration']){
       let bytes=0
       const pieces=names.filter(([f])=>f.startsWith(mode)).map(([file,z],i)=>{
          ok.deepEqual([file,z.mode,z.offset,z.sequence],[mode+String(i).padStart(2,'0')+'.json.gz',mode,bytes,i])
          const buf=Buffer.from(z.bytes,'base64')
          bytes+=buf.length
          return buf
       })
       const d=gun(Buffer.concat(pieces))
       ok.equal(d.mode,mode)
       checks.push(legacy(d,n,mode))
    }
 }
 ok.deepEqual(checks,doc.rows)
 const totals=['checkpoints','polls','retries','gaps_over_s'].map(k=>checks.reduce((a,r)=>a+r[k],0))
 ok.deepEqual(totals,[84163,11656,49,0])
 console.log('Rechecked',checks.length,'histories',...totals)
}
if(require.main===module)run()
