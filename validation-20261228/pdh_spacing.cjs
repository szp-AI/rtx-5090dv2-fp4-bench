'use strict';
const assert=require('node:assert/strict');
function validate(d){
  const s=d.pdh_spacing;
  assert.deepEqual(Object.keys(s).sort(),['delays','schema','source']);
  assert.equal(s.schema,'continuous-second-reader/1');
  assert.equal(s.source,d.sources['pdh_spacing.py']);
  const q=d.pdh_pair.reads;
  let all=0,h=0;
  for(let j=0;j<q.length;j++){
    const v=q[j],prev=q[j-1];
    assert(v[1]||v[2]);
    if(j>0)assert((v[1]&&prev[1])||(v[2]&&prev[2]));
    if(v[1])continue;
    const row=s.delays[h++];
    assert.equal(row.length,2);
    assert.equal(row[0],j);
    const n=row[1];
    assert(Number.isSafeInteger(n)&&n>=90000000&&n<v[4]);
    all+=n;
  }
  assert.equal(h,s.delays.length);
  return {held:h,delay_ns:all,discontinuous:0}
}
module.exports={validate};

