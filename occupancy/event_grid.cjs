// Independent binary search on positive IEEE binary32 bit patterns.
// Input: JSON array of integer event nanoseconds. No device or file access.
'use strict';
const fs=require('node:fs');
const buf=new ArrayBuffer(4), bits=new Uint32Array(buf), f=new Float32Array(buf);
function image(index) {
  bits[0]=index;
  const y=f[0]*1000000, a=Math.floor(y), frac=y-a;
  return a+Number(frac>0.5 || (frac===0.5 && (a&1)===1));
}
function possible(n) {
  if(!Number.isSafeInteger(n) || n<=0 || n>=1000000000) return false;
  // Exclude 1000.0 and all larger milliseconds.
  let lo=1,hi=0x447a0000;
  while(lo<hi) {
    const mid=Math.floor((lo+hi)/2);
    if(image(mid)<n) lo=mid+1;
    else hi=mid;
  }
  return lo<0x447a0000 && image(lo)===n;
}
const ns=JSON.parse(fs.readFileSync(0,'utf8'), (k,v,c) =>
  typeof v==='number' && /[.eE]/.test(c.source) ? null : v);
if(!Array.isArray(ns)) throw new Error('array expected');
process.stdout.write(JSON.stringify(ns.map(possible)));
