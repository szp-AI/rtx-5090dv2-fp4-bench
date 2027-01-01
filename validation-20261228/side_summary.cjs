'use strict'
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict')
const q=JSON.parse(fs.readFileSync(path.join(__dirname,'side_intervals.json')))
a.equal(q.format,'passive-3d-groups-1')
a.equal(q.threshold,10)
a.equal(q.comparison,null);a.equal(q.settled_work,null)
a.deepEqual(q.segments.map(v=>v.complete),[false,false,true])
const groups=['low','middle','high'],add=t=>t.reduce((x,y)=>x+y,0)
if(process.argv[2]){
  const all=JSON.parse(fs.readFileSync(process.argv[2]))
  a(all.closed);a.equal(all.series.length,3)
  for(const [j,v] of all.series.entries()){
    const r=q.segments[j],s=v.study,d=v.diagnostic
    a.equal(v.complete,r.complete);a.equal(v.api_inconsistent,0);a.equal(v.can_compare,false)
    a.equal(r.boundaries,d.boundaries);a.equal(r.faults,d.invalid)
    a.equal(r.disagree,s.disagree);a.equal(r.accepted_periods,s.valid)
    for(const side of ['A','B']){
      const column=k=>groups.map(t=>s[side][t][k])
      a.deepEqual(r.count[side],column('periods'))
      if(v.complete){
        a.deepEqual(r.other[side],column('other'))
        a.deepEqual(r.blocks[side],column('stable'))
      }
    }
    if(!v.complete)continue
    a.equal(r.periods,s.periods);a.deepEqual(r.removed,s.rejected)
    a.equal(r.available,v.residual.eligible);a.equal(r.missing_only_counters,v.residual.missing)
    a.deepEqual(r.invalid_masks,d.mask_counts);a.deepEqual(r.issues,d.reasons);a.deepEqual(r.affected_main,d.main_affected)
  }
}
for(const seg of q.segments){
  a.equal(seg.disagree,0)
  a.deepEqual(seg.count.A,seg.count.B)
  a.equal(add(seg.count.A),seg.accepted_periods)
  a(6*seg.accepted_periods<seg.boundaries)
}
const z=q.segments.at(-1)
a.equal(z.periods*30,7200);a.equal(z.boundaries,z.periods*6+1)
a.equal(z.periods-add(Object.values(z.removed)),z.accepted_periods)
a.equal(add(z.invalid_masks),z.boundaries);a.equal(z.faults,z.boundaries-z.invalid_masks[0])
for(const v of z.issues){
  a.equal(add(v.slice(0,4)),add(v.slice(5)));a.equal(v[5],0)
  a(v[4]<=add(v.slice(5)))
}
a.deepEqual(z.affected_main,[0,0])
const lost=z.periods-z.removed.both-z.removed.status-z.accepted_periods
a.equal(z.available-lost,z.accepted_periods)
a.equal(lost,z.missing_only_counters)
for(const side of ['A','B']){
  const n=z.count[side],s=z.other[side],m=z.blocks[side]
  a.equal(n[2]+s[2],0)
  a(n.every((v,i)=>v>=4*m[i]&&m[i]>=0))
  a(s[0]/n[0]/6<=1e6&&s[1]/n[1]/6>1e6&&s[1]/n[1]/6<3e6)
  let choices=0
  for(let high=0;high<=lost;high++)for(let low=0;low<=lost-high;low++){
    a(!(n[0]+low>=q.threshold&&n[2]+high>=q.threshold));choices++
  }
  console.log(side,n,'assignments without reaching the gate',choices)
}
