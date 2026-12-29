'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),crypto=require('node:crypto');
const {plan,review,same}=require('./independent74.cjs'),sha=v=>crypto.createHash('sha256').update(v).digest('hex');
const read=k=>fs.readFileSync(path.resolve(__dirname,k));
const obj=k=>JSON.parse(read(k));
const size=114688;
function readRun(meta,k){
 const n=Math.ceil(meta.size/size),rows=[];
 assert(n>0&&n<=120);assert.equal(n,meta.parts.length);
 for(const [i,t] of meta.parts.entries()){
   const name=k+String(i).padStart(2,'0')+'.json.gz';
   assert.equal(name,t.name);
   const buf=read(name);
   assert.equal(sha(buf),t.stored);assert(buf.length<=size*2);
   const v=JSON.parse(z.gunzipSync(buf,{maxOutputLength:2*size}));
   const payload=Buffer.from(v.bytes,'base64');
   assert.deepEqual(v,{sequence:i,offset:size*i,mode:k,bytes:payload.toString('base64')});
   assert.equal(payload.length,t.length);assert.equal(t.length,Math.min(size,meta.size-size*i));
   assert.equal(sha(payload),t.raw);rows.push(payload);
 }
 const all=Buffer.concat(rows);
 assert.equal(all.length,meta.size);assert.equal(sha(all),meta.capture);
 const logical=z.gunzipSync(all,{maxOutputLength:80*1024*1024});
 assert.equal(sha(logical),meta.logical);const d=JSON.parse(logical);
 assert.equal(d.mode,k);assert.equal(d.kind,'device');assert.equal(d.tag,'late');
 const allowed=new Set(['late','device','pilot','duration']);
 function inspect(v){
   if(v===null||typeof v==='boolean')return;
   if(typeof v==='number'){assert(Number.isFinite(v)&&Math.abs(v)<2**53);return;}
   if(typeof v==='string'){assert(allowed.has(v)||/^[0-9a-f]{64}$/.test(v));return;}
   if(Array.isArray(v)){v.forEach(inspect);return;}
   assert(v&&typeof v==='object');Object.values(v).forEach(inspect);
 }
 inspect(d);
 const labels=d.segment.page_hashes;
 assert.equal(new Set(labels).size,d.segment.units/16);
 assert(d.segment.record_hash.length===64&&labels.every(v=>v.length===64));
 return all;
}
function main(){
 assert([2,4].includes(process.argv.length));
 let refs=process.argv.slice(2).map(q=>fs.readFileSync(q));if(!refs.length)refs=null;
 const catalog=obj('catalog74.json'),stats=obj('analysis74.json');
 assert.deepEqual(obj('policy74.json'),plan);
 assert.deepEqual(Object.keys(catalog).sort(),['duration','pilot']);
 assert.deepEqual(Object.keys(stats).sort(),['duration','pilot']);
 for(const k of ['pilot','duration']){
   const b=readRun(catalog[k],k),q=review(b,refs);
   same(q,stats[k]);assert(q.ready);
   if(k==='duration')assert.equal(q.pilot,stats.pilot.source);
   console.log('Exact bytes and independent calculations',k,q.shots,q.required,q.duration_pass);
 }
 console.log(refs?'All ordered receipts reproduced from local numerical manifests.':'No reference manifests supplied. Receipt digests counted only.');
}
module.exports={readRun};
if(require.main===module)main();
