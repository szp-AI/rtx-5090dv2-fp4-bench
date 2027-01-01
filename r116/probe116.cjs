'use strict';
// Use actual sparsity-selected products, form a signed basis per input, and accumulate in exact quarter units.
const fs=require('node:fs'),path=require('node:path'),A=require('node:assert/strict');
const {signature,verify,rows,cols,indices,alphabet}=require('./columns116.cjs');
const sha=v=>require('node:crypto').createHash('sha256').update(v).digest('hex');
const read=f=>fs.readFileSync(path.join(__dirname,f));
const W=510*128*64;
const keys=['q0','xv32O3','carry','scalar'];
function assemble(){
  const catalog=verify().walsh.samples,series=[],signals=[];
  const mark=sha(read('columns116.json'));
  A.equal(mark,'544c7b1abd6796036843dc129fd9614cd69e22c68ace0f7f20c01d03a8aa8606');
  const result=new Float32Array(W);
  for(let i=0;i<28;i++){
    const r=i%7,v=new Int16Array(W),sg=signature('walsh',i);
    for(let m=0;m<510;m++)for(let j=0;j<128;j++){
      const a=rows[7*(128*m+j)+r],b=indices[7*(8*m+(j>>4))+r];
      for(let k=0;k<64;k++){
        const u=cols[7*(64*m+k)+r];
        v[m*8192+j*64+k]=sg[k]*alphabet[(a*6+u)*6+b];
      }
    }
    for(const n of [1,32768]){
      for(let j=0;j<W;j++)result[j]=v[j]*n/2;
      const h=sha(result);A.equal(h,catalog[i].hashes[n===1?2:3]);
      keys.forEach((k,j)=>series.push(['control',i+44,j,k,k,n,'clear',h]));
    }
    for(const sign of [1,-1]){
      for(let j=0;j<W;j++)result[j]=(2*v[j]+sign*(j-W/2+Number(j>=W/2)))/4;
      const h=sha(result);
      keys.slice(2).forEach((k,j)=>series.push(['signed',i+44,j,k,k,1,sign===1?'plus':'minus',h]));
    }
    signals.push(v);
  }
  for(const [round,t] of ['c16','c24','c31','c32','c64','d32'].entries()){
    const acc=new Int32Array(W),count=Number(t.slice(1)),module=round===5?'scalar':'carry';
    let used=0;
    for(let k=0;k<count;k++){
      const n=8*(Math.floor((k+1)*4096/count)-Math.floor(k*4096/count));
      const i=(round*3+5*k)%28,a=signals[i];
      used+=n;
      let worst=0;
      for(let j=0;j<W;j++){
         acc[j]+=2*n*a[j];
         worst=Math.max(worst,Math.abs(acc[j]));result[j]=acc[j]/4;
      }
      A(worst<=used*416&&worst<2**24);
      series.push(['mixed',i+44,k,module,t,n,k?'keep':'clear',sha(result)]);
    }
    A.equal(used,32768);
  }
  A.equal(series.length,535);
  return {rows:series,columns:mark,throughput:null,device:false,control:224,signed:112,mixed:199,
       inputs:catalog.map(v=>v.hashes.slice(0,2)),words:535*W};
}
if(require.main===module){
  const doc=assemble();
  A.deepEqual(doc,JSON.parse(read('probe116.json')));
  console.log('R116 new controls, initial values and mixed steps',doc.rows.length,doc.words);
}
module.exports={assemble};
