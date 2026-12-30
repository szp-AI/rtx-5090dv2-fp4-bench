'use strict';
const {doc,verify}=require('./prl_notices.cjs'),{classify}=require('./notice_read.cjs');
const a=require('node:assert/strict');
verify(doc);
let n=0;
for(let k=1;k<=16;k++)for(let i=0;i<=k;i++){
 const make=(j)=>'WARN pool session ended with '+j+' submit(s) unresolved: '+i+' awaiting ACK, '+(k-i)+' awaiting writer notice; outcomes may be unknown, no replay';
 a.deepEqual(classify(make(k)),['unknown',i,k-i]);
 a.throws(()=>classify(make(k+1)));n++
}
for(const key in doc.rows)for(const field of ['need','accepted','writer','ack','optimistic','lag','confirmed']){
   const q=structuredClone(doc);q.rows[key][field]++;a.throws(()=>verify(q));n++
}
a.equal(n,173);console.log('Malformed notices and ledger edits refused:',n);
