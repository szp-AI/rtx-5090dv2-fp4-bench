'use strict';
const fs=require('node:fs'),path=require('node:path'),A=require('node:assert/strict'),z=require('node:zlib');
const {policy,verify}=require('./check115.cjs');
const samples=JSON.parse(fs.readFileSync(path.join(__dirname,'host115.json')));
const decks=process.argv.slice(2).map(k=>fs.readFileSync(k));
A.equal(decks.length,2);
const key=policy(),rehearsal=samples.rehearsal;
const checks=rehearsal.map(v=>verify(z.gzipSync(JSON.stringify(v)),decks,null,key,null));
A.deepEqual(checks.map(v=>v.prefix.label),['tap0','tap1','tap3','tap6']);
A.equal(new Set(checks.map(t=>t.record)).size,1);
for(const row of checks)A(row.mode==='rehearsal'&&row.kind==='host'&&row.qualified===null&&row.joint===null&&row.shots===64);
const sum=f=>checks.reduce((s,r)=>s+f(r),0);
A.deepEqual(samples,{rehearsal,total_ns:checks.map(v=>v.ns),consume_ns:checks.map(v=>v.prefix.check_ns),
    checked_bytes:sum(v=>v.prefix.checked_bytes),transfers:sum(v=>v.prefix.copies),extra_ops:0,
    checked_words:sum(v=>v.words),hardware:false});
console.log('R115 four host queues',samples.checked_bytes,samples.checked_words,samples.transfers);
