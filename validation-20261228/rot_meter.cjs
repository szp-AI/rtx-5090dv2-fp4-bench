'use strict'
// Independent meter and timeline for the held-out comparison. No hardware.
const a=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs')
const home=fs.existsSync(path.join(__dirname,'stream_exact.cjs'))?__dirname:path.resolve(__dirname,'../public')
const audit=require(path.join(home,'stream_exact.cjs')),spacing=require(path.join(home,'pdh_spacing.cjs'))
const natural=v=>Number.isSafeInteger(v)&&v>=0
const NS=1e9
const checked=(q,keys)=>a.deepEqual(Object.keys(q).sort(),keys.slice().sort())
const base='W limit enforced C util clock flags'.split(' '),load=['compute','external','new_mixed']
const main='start_ns e0_ns e1_ns sample_ns delta_mJ retry_bad'.split(' ')
const retried='census0_ns census1_ns power0_ns power1_ns'.split(' ')
function valid(q,idle,cols){
 checked(q,base.concat(load,cols))
 a(Object.values(q).every(x=>Number.isFinite(x)&&x>=0))
 a(cols.concat(['C','clock','util','flags','new_mixed']).every(k=>natural(q[k])))
 for(let j=1;j<4;j++)a(q[cols[j-1]]<=q[cols[j]])
 a(q.W>0&&q.W<(idle?170:2000)&&q.limit===400&&q.enforced===400&&q.C<(idle?60:63))
 a(q.util<=(idle?24:100)&&!(q.flags&232)&&q.external<35&&q.compute<.5&&q.compute<=q.external)
}
function meter(d){
 const cp=d.checkpoints,q=d.samples,retry=d.rechecks,stop=d.end_ns
 a(Array.isArray(cp)&&Array.isArray(q)&&Array.isArray(retry)&&q.length>=15)
 a(cp.length===d.rows.length*2+15&&natural(stop)&&stop>0&&stop<175*NS)
 a(d.seen===true&&d.after_release===true&&d.final_check===true)
 a(q[0].delta_mJ===0&&q[0].start_ns>0&&q[11].start_ns>=11900000000)
 let r=0
 for(const [j,x]of q.entries()){
   valid(x,j<12,main)
   if(j){
      const prev=q[j-1],dt=x.start_ns-prev.sample_ns
      a(dt>0&&x.delta_mJ>=prev.delta_mJ&&x.sample_ns<=stop)
      if(j<12)a(dt>=990000000)
      if(j>12)a(x.sample_ns-prev.start_ns<=NS)
   }
   if(j>=4)a(q.slice(j-4,j+1).some(v=>v.external<15))
   if(x.retry_bad){
      const v=retry[r++], [i,delay,n,u,w]=v
      a(v.length===5&&i===j&&n===x.retry_bad&&natural(delay)&&delay<350000000)
      valid(u,j<12,retried);valid(w,j<12,retried)
      a(u.census0_ns===x.start_ns&&u.power1_ns+delay<=w.census0_ns)
      a(w.census1_ns<=x.e0_ns&&x.e1_ns<=w.power0_ns&&w.power1_ns<=x.sample_ns)
      for(const k of base)a.equal(x[k],w[k])
      for(const k of load)a.equal(x[k],Math.max(u[k],w[k]))
   }
 }
 a.equal(r,retry.length)
 let last=0,seen=0
 const ends=[],owner=[]
 for(const [j,row]of cp.entries()){
   const [stamp,n]=row
   a(row.length===2&&natural(stamp)&&stamp>=last&&stamp<=stop)
   const needed=j<13||j+2>=cp.length||stamp-q[seen-1].start_ns>=205000000
   a.equal(n,needed?seen:-1)
   owner.push(seen-1)
   if(needed){a.equal(q[seen].start_ns,stamp);last=q[seen++].sample_ns}
   else last=stamp
   ends.push(last)
 }
 a.equal(seen,q.length)
 audit.clientEvidence(d);audit.counterEvidence(d);spacing.validate(d)
 const fields='phase index side tag count words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns'.split(' ')
 let start=0,prior=ends[12]
 for(const [i,x]of d.rows.entries()){
   const k=13+2*i
   checked(x,fields)
   a(fields.filter(key=>!['tag','phase','boundaries'].includes(key)).every(key=>Number.isSafeInteger(x[key])))
   const {include_start:u,begin_ns:v,end_ns:w,checked_ns:y}=x
   if(i%512===0)start=u
   a(y-start<100*NS&&u<173*NS&&u-q[owner[k]].start_ns<=NS)
   a(prior<=u&&u<=cp[k][0]&&ends[k]<=v&&w<=cp[k+1][0]&&ends[k+1]<=y&&y<=cp[k+2][0])
   prior=y
 }
 const i=q.findLastIndex(r=>r.sample_ns<=d.rows[0].include_start)
 const j=q.findIndex(r=>r.start_ns>=d.rows.at(-1).checked_ns)
 a(i===12&&j===q.length-2)
 const energy_mJ=q[j].delta_mJ-q[i].delta_mJ,
       elapsed_energy_ns_x2=q[j].e0_ns+q[j].e1_ns-q[i].e0_ns-q[i].e1_ns
 a(energy_mJ>0&&elapsed_energy_ns_x2>0)
 let max_gap_ns=0
 for(let k=i;k<j;k++)max_gap_ns=Math.max(max_gap_ns,q[k+1].sample_ns-q[k].start_ns)
 return {observations:q.length,peak_C:Math.max(...q.map(s=>s.C)),energy_mJ,elapsed_energy_ns_x2,
         max_gap_ns,sample_bounds:[i,j]}
}
module.exports={meter,checked,natural}
