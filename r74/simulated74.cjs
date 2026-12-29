'use strict';
// Generated parser tests only. No measurements.
const fs=require('node:fs'),a=require('node:assert/strict');
const {review,same,windows}=require('./independent74.cjs');
const q=JSON.parse(fs.readFileSync(0,'utf8'));
a.equal(q.synthetic_only,true);
const record=Buffer.from(q.fake_payload,'base64');
const v=review(record,null);
same(q.expected,v);
a.equal(v.duration_pass,v.shots===2048?null:v.shots===86096);
console.log('Generated control verified independently',v.shots);
