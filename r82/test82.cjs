'use strict';
const a=require('node:assert/strict'),fs=require('node:fs'),z=require('node:zlib'),path=require('node:path');
const h=require('./check82.cjs');
const {cat,flow}=h.baseAudit();
const x=JSON.parse(z.gunzipSync(fs.readFileSync(path.join(__dirname,'core82.json.gz'))))[11];
const q=cat[11],p=h.baseline(...q.case);
h.source(q,p);
let rejected=0;
function refuse(fn){a.throws(fn,a.AssertionError);rejected++;}
for(const [r,i,v] of [[10,3,52],[5,0,56],[1,4,2],[1,5,3],[0,1,60],[0,2,1],[2,0,2],[12,6,1],[-1,0,0]]){
    const y=structuredClone(x);a.notEqual(y.at(r)[i],v);y.at(r)[i]=v;
    refuse(()=>h.replay(q,y));
}
for(const k of ['stack','loads','local','stores'])refuse(()=>h.replay({...q,[k]:1},x));
for(const k of ['start','end','pads','count','other','mma']){
    refuse(()=>h.replay({...q,loop:{...q.loop,[k]:q.loop[k]+1}},x));
}
refuse(()=>h.replay({...q,registers:60},x));
refuse(()=>h.source(q,p.toReversed()));
refuse(()=>h.source(q,[...p,1]));
for(const r of [2,4]){
    let c=8/r,arr=h.representatives(r);
    a.equal(new Set(arr.map(x=>x.join(''))).size,840);
    a.deepEqual(h.owners(r),flow.bases[r/2-1]);
    for(const m of arr){
        const i=[...new Set(m.map(n=>n/c|0))],j=[...new Set(m.map(n=>n%c))];
        a.deepEqual(i,Array.from({length:r},(_,i)=>i));a.deepEqual(j,Array.from({length:c},(_,i)=>i));
    }
}
const first=h.entry(q,flow.trace[11],p,11);
const second={...first,body:'contrast',adj:[192,0],i:101};
a.deepEqual(h.select([first,second]),[second,first]);
for(const k of ['regs','other','dev','gap','first','renames','sq','short','maxgap','below8']){
    refuse(()=>h.select([first,{...second,[k]:first[k]+1}]));
}
console.log('Replayed reference and rejected',rejected,'invalid records or pairings');
