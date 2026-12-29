'use strict';
// Evaluate the zero-allowance model backwards from the host return deadlines.
const fs=require('node:fs'), zlib=require('node:zlib'), path=require('node:path'),
  assert=require('node:assert/strict'), v=require('./stream_exact.cjs');
function margin(rows) {
  const min=(x,y)=>x<y?x:y;
  let up=null,compute=null,previous=null,spare=null;
  for(let j=rows.length-1;j>=0;--j) {
    assert(rows[j].length===10&&rows[j].every(x=>Number.isSafeInteger(x)&&x>=0));
    const [,ready,,,deadline,,,u,c,d]=rows[j].map(BigInt);
    const end=previous===null?deadline:min(deadline,previous);
    const latest=compute===null?end-d:min(end-d,compute);
    previous=latest+d;
    compute=latest-c;
    up=(up===null?compute:min(up,compute))-u;
    const delta=up-ready;
    spare=spare===null?delta:min(spare,delta);
  }
  assert.notEqual(spare,null);
  return spare;
}
function check(folder) {
  const read=k=>JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(folder,k+'.json.gz'))));
  const data=read('times');
  v.schedule(data,read('run').elapsed_ns);
  assert.equal(data.length,57568);
  assert.equal(margin(data),89001n);
  console.log('Independent backwards deadline margin 89001 ns');
}
if(require.main===module)check(process.argv[2]);
module.exports={margin,check};
