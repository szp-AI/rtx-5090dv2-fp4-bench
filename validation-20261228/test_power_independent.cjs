'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),checker=require('./power_independent.cjs');
const b=1000000000n,epoch=1785648000000000000n;
function stream(size,step,base,i){
  const data=[],utc=[];
  for(let j=0;j<=size;j++){
    const n=BigInt(j),v=n*step+100000n+(n*5419n)%700000n;
    const t=base+v;
    let adj=i===1&&t>=38n*b?-2n*b:i===2&&t>=75n*b?b/10n:i===3&&t>=128n*b?-11n*b:i===4&&t>=152n*b?3n*b:0n;
    let row=[n,v,v+60000n,v+100000n,t/2500n-(base+100000n)/2500n,400000n,400000n,400000n,400000n,400000n,55n,100n,2782n,14001n,4n,v+100000n+adj];
    if(!base&&i===5&&j===146)row[5]=350000n;
    if(!base&&i===7&&j===25)row[6]=435000n;
    if(base&&i===6&&j===130)continue;
    data.push(row);utc.push(epoch+base+row[15]);
    if(i===1&&base>38n*b)row[15]+=2n*b;
  }
  return [data,utc];
}
const reports=fs.readFileSync(0,'utf8').trim().split(/\r?\n/).map(x=>JSON.parse(x));
assert.equal(reports.length,9);
for(let i=0;i<9;i++){
  const long=i===8;
  const [x,a]=stream(long?84600:224,b,0n,i),[y,c]=stream(long?55000:235,999713000n,long?31808271337000n:48223130000n,i);
  const start=long?epoch+1300000000n:null;
  const z=reports[i];
  checker.verify(x,y,a,c,z,start);
  if(long)z.elapsed_day.energy_mJ[1]+=1;
  else z.whole[1].peak_instant_mW+=1;
  assert.throws(()=>checker.verify(x,y,a,c,z,start));
}
console.log('9 cross-engine cases including a complete day, 9 rejected mutations');
