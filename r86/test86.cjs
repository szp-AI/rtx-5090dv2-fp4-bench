'use strict';
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const {metadata,scatter,validate}=require('./layout86.cjs');
const read=name=>JSON.parse(fs.readFileSync(path.join(__dirname,name)));
const ds=read('layout86.json'),reference=read('inputs86.json');
let failures=0;
function bad(fn,expect){assert.throws(fn,expect);failures++;}
for(const [i,q] of ds.cases.entries()){
   const s=reference.samples[i],good=metadata(q,s,i);
   for(const key of ['words','physical','reordered','rounds'])
       bad(()=>metadata({...q,[key]:q[key]+1},s,i));
   for(const key of ['masks','scales']){
      const a=q[key];
      for(const k of [0,Math.floor(a.length/2),a.length-1]){
         const b=a.slice(0,k)+(a[k]==='0'?'1':'0')+a.slice(k+1);
         bad(()=>metadata({...q,[key]:b},s,i));
      }
   }
   const damaged=q.quarters.slice();damaged[0]--;
   bad(()=>metadata({...q,quarters:damaged},s,i));
   bad(()=>metadata({...q,out:'0'.repeat(64)},s,i));
   if(i===0){
      const buf=Buffer.alloc(510*3*8192);
      for(let pattern of [0x00,0x88]){
         buf[0]=pattern;
         bad(()=>scatter(buf,good,0,0),/zero in stored A/);
      }
      buf[0]=0x11;
      for(let p of [1,2])for(let side of [0,1])for(let bit of [0,1,6,7]){
         const pos=8192*p+4096*side;buf[pos]=1<<bit;
         bad(()=>scatter(buf,good,p,side),/padding/);buf[pos]=0;
      }
      for(let n of [0,1,5,15]){
        const copy=Buffer.from(good);copy.fill(n*17,0,4);
        bad(()=>scatter(buf,copy,0,0),/metadata/);
      }
   }
}
assert.equal(failures,130);
assert.equal(validate().quarter_exceptions,6278656);
console.log('Rejected',failures,'descriptor, layout or binding faults');
