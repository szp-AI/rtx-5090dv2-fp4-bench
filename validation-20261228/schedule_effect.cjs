'use strict';
// Independent R75 replay. Check the original groups by traversing repetitions,
// then replace each slow batch in a copy and sum the resulting total directly.
const fs=require('node:fs'),assert=require('node:assert/strict'),Z=require('node:zlib'),
 H=require('node:crypto'),path=require('node:path');
const raw='820b8792484156726399c938911d33f6de54924b1c120462461ead4588cc90ad',
 review='cce986b487deee053af3be0ae3570d2f026556a7efa3f11d431fb7506483021e',
 width=4*70093866270720,cut=127000000;
const timed=['d2','t2','t4','b2','b4'],baseline=['q0','aa'],names=baseline.concat(['u2','s2','p2','u4','s4'],timed);
const sum=x=>x.reduce((a,b)=>a+b,0),tops=(ns,n)=>width*n/(ns*1000),seq=n=>Array.from({length:n},(_,i)=>i);
function audit(doc){
 assert.equal(doc.logical,width);assert.equal(doc.source,raw);assert.equal(doc.review,review);
 assert.equal(doc.threshold_ns,cut);assert.equal(doc.version,1);assert.equal(doc.fixed_duration,null);
 assert.deepEqual(doc.columns,'wall_sum event_sum slow_count slow_sum fastest_wall fastest_event'.split(' '));
 const x=doc.groups;assert.deepEqual(Object.keys(x).sort(),[...names].sort());
 const base=sum(baseline.flatMap(k=>x[k].map(r=>r[0]))),r=tops(base,96);
 const summary={};
 for(const [k,sets]of Object.entries(x)){
   assert.equal(sets.length,6);
   const values=sets.map(row=>{
     assert.equal(row.length,6);
     const [full,event,miss,heavy,best,fastEvent]=row;
     assert(row.every(v=>Number.isSafeInteger(v)&&v>=0));
     assert(miss<=8&&fastEvent>0&&fastEvent<=best&&event>=8*fastEvent&&event<=full);
     assert(miss?heavy>miss*cut:heavy===0);
     assert.equal(best>cut,miss===8);
     const count=8-miss,rest=full-heavy;
     assert(full>=best*8&&rest>=best*count&&rest<=cut*count);
     assert(!count||rest-best<=(count-1)*cut);
     return rest+best*miss
   });
   const wall=sum(sets.map(x=>x[0])),alt=sum(values);
   summary[k]={observed:tops(wall,48),replaced:tops(alt,48),slow:sum(sets.map(x=>x[2])),delta:100*(base-2*alt)/(2*alt)};
 }
 const bundles={};
 for(const all of [false,true]){
    const pool=names.filter(v=>all||!timed.includes(v));
    const minima=i=>seq(6).map(q=>Math.min(...pool.map(k=>x[k][q][i])));
    const wall=minima(4);
    bundles[all?'all':'uninstrumented']=[tops(sum(wall),6),tops(sum(minima(5)),6),tops(Math.min(...wall),1)]
 }
 return {reference:r,summary,bundles}
}
function decode(file,digest,gz=false){
 const b=fs.readFileSync(file);
 assert.equal(H.createHash('sha256').update(b).digest('hex'),digest);
 return JSON.parse(gz?Z.gunzipSync(b):b)
}
function fromRelease(dir) {
 const get=(k,h,zip=false)=>decode(path.join(dir,k),h,zip);
 const m=get('catalog75.json','df711628df9d7c7f1ec72efdc919fb50e7ce54d39b02e8b39a96e15af8ad4417');
 assert.equal(m.sha,raw);assert.equal(m.size,20322432);assert.equal(m.parts.length,178);
 const data=Buffer.alloc(m.size);
 for(let i=m.parts.length-1;i>=0;i--){
   const q=m.parts[i],file='part'+String(i).padStart(3,'0')+'.json.gz';
   assert.equal(q.name,file);
   const c=get(file,q.stored,true),b=Buffer.from(c.b,'base64');
   assert.equal(c.i,i);assert.equal(c.left,i*114688);assert.equal(b.toString('base64'),c.b);
   assert.equal(q.size,b.length);assert.equal(H.createHash('sha256').update(b).digest('hex'),q.sha);
   assert.equal(b.copy(data,c.left),q.size);
 }
 assert.equal(H.createHash('sha256').update(data).digest('hex'),raw);
 return [JSON.parse(Z.gunzipSync(data)),get('analysis75.json',review)]
}
function replay(doc,record,verdict) {
 const rows=record.rows.slice(24);
 assert(record.complete&&record.after_release&&record.final_check&&record.seen);
 assert.equal(verdict.source,raw);assert(verdict.timing_eligible&&verdict.energy.consistent&&verdict.energy.enough_coverage);
 assert.equal(verdict.duration,null);assert.equal(verdict.scored,rows.length);assert(verdict.gap_ns<=1e9&&verdict.gap_ns>0);
 assert.equal(sum(record.rows.map(r=>r.launches)),900);assert.equal(rows.length,576);
 assert(record.rows.every(r=>r.boundaries&&r.errors===0&&r.count===4&&r.words===16711680));
 const trial=audit(doc);
 for(const [i,r] of rows.entries()){
    assert(r.phase==='measure'&&r.pos===i%144&&r.side===Math.floor(i/144));
    assert(r.event_ns>0&&r.event_ns<=r.wall_ns&&r.wall_ns===r.end_ns-r.begin_ns);
    assert(r.include_start<=r.begin_ns&&r.end_ns<=r.checked_ns&&r.with_checks_ns===r.checked_ns-r.include_start);
    assert(r.launches===(baseline.includes(r.tag)?4:1));
    assert.equal(!!r.markers,timed.includes(r.tag));
    assert(r.include_start>=record.rows[i+23].checked_ns)
 }
 for(let j=0;j<48;j++) {
    const part=rows.slice(j*12,j*12+12);
    assert.deepEqual(part.map(r=>r.tag).sort(),[...names].sort());
    assert(part.every(r=>r.index===part[0].index));
 }
 const ordered=[...rows].sort((x,y)=>x.wall_ns-y.wall_ns);
 for(const k of names){
    const original=ordered.filter(r=>r.tag===k),replaced=[];assert.equal(original.length,48);
    const units=seq(6).map(i=>{
       const selected=original.filter(r=>r.index===i+2);
       assert.deepEqual(selected.map(r=>r.side).sort(),[0,0,1,1,2,2,3,3]);
       const w=selected.map(r=>r.wall_ns),e=selected.map(r=>r.event_ns),tail=w.filter(t=>t>cut);
       replaced.push(...w.map(t=>t>cut?w[0]:t));
       return [sum(w),sum(e),tail.length,sum(tail),w[0],Math.min(...e)]
    });
    assert.deepEqual(units,doc.groups[k]);
    assert.equal(trial.summary[k].replaced,tops(sum(replaced),48));
    assert.equal(trial.summary[k].slow,verdict.scores[k].slow);
    if(timed.includes(k)){
       const h=verdict.profiles[k];assert.equal(h.position_known,48);
       assert([h.slow_known,h.unbalanced,h.slow_unbalanced].every(v=>v===trial.summary[k].slow));
    }
 }
 for(const [group,all] of [['all',true],['uninstrumented',false]]){
    const ok=rows.filter(r=>all||!timed.includes(r.tag));
    const keep=(arr,key)=>[...arr].sort((a,b)=>a[key]-b[key]).reduce((out,row)=>out.has(row.index)?out:out.set(row.index,row[key]),new Map());
    const wall=[...keep(ok,'wall_ns').values()],event=[...keep(ok,'event_ns').values()];
    assert.deepEqual(trial.bundles[group],[tops(sum(wall),6),tops(sum(event),6),tops(wall[0],1)]);
 }
 return trial
}
if(require.main===module){
 const doc=JSON.parse(fs.readFileSync(path.join(__dirname,'schedule_effect.json')));
 const res=process.argv.length>2?replay(doc,...fromRelease(process.argv[2])):audit(doc);
 for(const [i,v] of [[1,0],[2,9],[3,30],[4,1],[5,-1]]){
   const m=structuredClone(doc);m.groups.q0[2][i]=v;assert.throws(()=>audit(m));
 }
 console.log(res.reference,res.bundles)
}
module.exports={audit,replay,fromRelease};

