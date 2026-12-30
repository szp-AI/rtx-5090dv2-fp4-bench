'use strict';
const fs=require('node:fs'),zip=require('node:zlib'),a=require('node:assert/strict');
const {doc,verify}=require('./lane_order.cjs');
let n=0;
verify(doc);
for(const k in doc.programs){
 const d=structuredClone(doc);
 d.programs[k].hints^=1;
 a.throws(()=>verify(d));n++
}
if(process.argv[2]){
 const raw=JSON.parse(zip.gunzipSync(fs.readFileSync(process.argv[2])));
 verify(doc,raw,fs.readFileSync(process.argv[3],'ascii'));
 for(const k of Object.keys(raw)){
   const next={...raw,[k]:raw[k].slice()};
   next[k][3]=raw[k][3].replace(/OMMA\..*?\.reuse/,t=>t.replace('.reuse',''));
   a.throws(()=>verify(doc,next));n++
 }
 a.throws(()=>verify(doc,raw,'SCALAR ONLY PASS\n'));n++
}
console.log('Rejected lane record changes',n)
