'use strict';
// Independent address and schedule reconstruction, not a second CPU byte run.
const fs=require('node:fs'),path=require('node:path'),h=require('node:crypto'),a=require('node:assert/strict');
const grab=k=>fs.readFileSync(path.join(__dirname,k));
const digest=b=>h.createHash('sha256').update(b).digest('hex');
const d=JSON.parse(grab('tap_host.json')),z=JSON.parse(grab('tap_phase.json'));
a.equal(d.code,digest(grab('tap_replay.py')));a.equal(d.phase,digest(grab('tap_phase.py')));
a.equal(d.phase,z.source);a.equal(d.consumer,'e7588ada689c0153e5a6f6eb77fccb8f89c17f8757cca18fa674d4e77c42629a');
a.equal(d.mode,'CPU-only');a.equal(d.device,false);a.equal(d.credited_operations,0);a.equal(d.negative_states,136);
a.equal(d.source_row_count,256);a.equal(d.reference_count,64);
a.deepEqual(d.policies.map(x=>x.name),['first180','tight31','three','six']);
const total=[0,0,0,0],PAD=16384,U=557056,B=16711680;
for(const s of d.policies){
  const x=z.rows.find(r=>r.kind===s.name),m=x.m,found=new Set(),keys=new Set(),trial=[];
  a.equal(s.m,m);a.equal(s.jobs,360);
  let count=0,amount=0,words=0;
  for(let i=0;i<360;i++){
    const r=((z.policies[s.name][i%12]+Math.floor(i/12))*(m===6?7:1))%30,slot=i%6;
    const token=i%12<6?150:105;
    keys.add(slot*30+r);found.add((slot+6*(token===105))*30+r);
    if(!trial[i%12]&&r%6!==slot)trial[i%12]=[slot,token,r,(7*r)%30];
    let end=PAD;
    for(let step=0;step<30;step++){
      end+=2*PAD;count+=2;amount+=2*PAD;
      const groups=new Set();
      for(let k=0;k<m;k++){
        const g=(step+7*r+30*k/m)%30;groups.add(g);
        const from=PAD+U*g,to=PAD+step*(m*U+2*PAD)+2*PAD+k*U;
        a.equal(to,end);a(from>=PAD&&from+U<=PAD+B);
        end+=U;words+=U/4;amount+=U;count++;
      }
      a.equal(groups.size,m);
    }
    a.equal(end-PAD,x.bytes_per_job);
  }
  a.equal(keys.size,180);a.equal(found.size,360);
  a.equal(s.address_plans,keys.size);a.equal(s.slot_rotations,keys.size);a.equal(s.joint,found.size);
  a.deepEqual(s.first_copy_witnesses,trial);
  for(const [slot,token,r,g]of trial){
    for(let j=slot+(token===105?6:0);j<60;j+=12)a.notEqual((7*j)%30,g);
  }
  a.equal(s.checked_words,words);a.equal(s.checked_bytes,amount);a.equal(s.copies,count);
  a.equal(s.omitted_words_rejected,24);
  for(let i=0;i<4;i++)total[i]+=[amount,words,count,s.omitted_words_rejected][i];
}
if(process.argv[2])for(const [name,key] of Object.entries(d.locks)){
 const get=k=>fs.readFileSync(path.join(process.argv[2],name,k)),manifest=get('SHA256SUMS');
 a.equal(digest(manifest),key);
 for(const row of manifest.toString().trimEnd().split(/\r?\n/)){
   const [hash,name]=row.split('  ');a.equal(path.basename(name),name);a.equal(digest(get(name)),hash);
 }
}
console.log("Rebuilt CPU-only totals: bytes, words, copies, omissions",total);
