'use strict'
const a=require('node:assert/strict'),fs=require('node:fs'),f=require('./check144.cjs')
const group=fs.readFileSync(0,'utf8').trim().split(/\r?\n/).map(JSON.parse)
a.deepEqual(group.pop(),['rejected',324])
a.equal(group.length,4)
let n=0
for(const [j,[label,d,reported]] of group.entries()){
 a.equal(label,'synthetic')
 const check=()=>f.replay(d)
 a.deepEqual(check(),reported)
 a.equal(reported.score.eligible,j<3)
 if(j!==0)continue
 function change(table,field,value){
   const old=table[field]
   try{table[field]=value;a.throws(check);n++}finally{table[field]=old}
 }
 for(const k of ['complete','seen','after_release','final_check'])change(d,k,false)
 change(d,'plan','')
 change(d.source,'session144.py','1'.repeat(64))
 change(d.identity,'context',1)
 change(d.device_capacity,'q0',1)
 change(d.witness.links[0],2,'')
 change(d.transfers,'results',2439)
 change(d.client_checks[0],1,1)
 change(d.paired_queries[0],4,1)
 change(d.identity.observations[0],0,0)
 change(d.samples[11],'W',170)
 change(d.samples[20],'limit',500)
 change(d.samples[20],'enforced',499)
 change(d.samples[20],'C',63)
 change(d.samples[70],'delta_mJ',0)
 change(d.checkpoints[18],0,1)
 change(d,'decision','a69')
 for(const i of [0,9,10,29,30,129,130,321,322,609]){
  const r=d.rows[i]
  for(const [k,v] of Object.entries({index:false,slot:-1,rounds:4,boundaries:1,words:1,errors:1,
    submit_ns:r.begin_ns,begin_ns:r.include_start,checked_ns:r.end_ns,wall_ns:1,inside_ns:0,event_ns:r.event_ns+1000000})){
     change(r,k,v)
  }
  for(const k of [0,1,2,3]){
    change(r.guards,k,0);change(r.bundle,k,99);change(r.jobs,k,'none')
    change(r.spans[k],3-k,r.spans[k][3-k]+1000000)
  }
 }
 for(const i of [0,1,17,18,140,287]){
   const x=d.draws[i]
   change(x,0,d.rows[i+321].checked_ns)
   change(x,1,d.rows[i+322].include_start)
   change(x,2,false)
   change(x,2,1-x[2])
 }
 a.deepEqual(check(),reported)
}
a.equal(n,324)
console.log('Four complete mock acquisitions matched. Independent controls rejected',n,'No measurement')
