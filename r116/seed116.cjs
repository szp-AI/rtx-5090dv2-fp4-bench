'use strict';
// Count matching bytes before each signed C upload and after it, using the exact integer basis.
const fs=require('node:fs'),path=require('node:path'),A=require('node:assert/strict');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r104'))?'..':'../release');
const {basis,marker}=require(root+'/r104/labels104.cjs');
const {roster}=require(root+'/r105/verify105.cjs');
const {signature}=require('./columns116.cjs');
const read=k=>JSON.parse(fs.readFileSync(path.join(__dirname,k)));
const W=4177920;
function sameBytes(u,v){
 const d=u^v;
 const marks=(~(((d&0x7f7f7f7f)+0x7f7f7f7f)|d)&0x80808080)>>>7;
 return Math.imul(marks,0x01010101)>>>24;
}
function tag(k){return k==='minus'?-1:k==='plus'?1:0}
function check(sample,rows,offset){
  const a=Array.from({length:7},(_,j)=>basis(j)),buf=new ArrayBuffer(12);
  const f=new Float32Array(buf),bits=new Uint32Array(buf);
  const groups=new Set(['carry','scalar']),cal=[],omissions=[];
  let count=0,prev=undefined,worst=[0,0],initial=0;
  const sign=Array.from({length:28},(_,j)=>Int8Array.from(signature(offset===44?'walsh':'plain',j)));
  for(let i=0;i<rows.length;i++){
     const [,index,,arm,,n,state,h]=rows[i],s=tag(state),label=index-offset;
     if(s){
       const p=rows[i-1],prior=tag(p[6]),m=p[5];
       A.equal(p[1],index);A(p[0]==='control'||p[0]==='signed');
       const code=sign[label],base=a[label%7];
       let x=0,y=0;
       for(let k=0;k<W;k++){
         const c=marker(k),v=2*base[k]*code[k&63];
         f[0]=s*c/4;f[1]=(v*m+prior*c)/4;f[2]=(v*n+s*c)/4;
         x+=sameBytes(bits[0],bits[1]);y+=sameBytes(bits[0],bits[2]);
       }
       initial+=Number(x===W*4);
       cal.push([i,x,y]);worst[0]=Math.max(worst[0],x);worst[1]=Math.max(worst[1],y);
     }
     if(groups.has(arm)&&(state==='clear'||state==='full'))omissions.push(i);
     if(!s&&prev===h)count++;
     prev=h;
  }
  A.deepEqual(sample.signed_byte_matches,cal);
  A.deepEqual(sample.worst_per_read,worst);
  A.equal(sample.initial_full_repeat,initial);
  A.equal(sample.final_full_repeat,count);
  A.equal(sample.results,rows.length);
  A.equal(sample.output_bytes,W*4*rows.length);
  A.deepEqual(sample.clears.map(x=>x[0]),omissions);
  A.equal(sample.signed,cal.length);
  A.equal(sample.zero_trials,omissions.length);
  A(sample.clears.every(v=>v[1]>=0&&v[1]<=W&&v[2]===0));
  A.equal(sample.small_full_repeat,sample.clears.filter(v=>v[1]===W).length);
  A.equal(sample.large_full_repeat,0);A.equal(sample.possible_repeat_after_complement,0);
  return [cal.length,worst,count];
}
const sample=read('seed116.json'),probe=read('probe116.json');
A.equal(sample.hardware,false);A.equal(sample.words,W);A.equal(sample.metric,null);
for(let i=0;i<256;i++){
  A.equal(sameBytes(i,i),4);A.equal(sameBytes(i,i^255),3);
  A.equal(sameBytes(i*0x01010101,(i^255)*0x01010101),0);
}
console.log('Signed byte reuse',check(sample.previous,roster,16),check(sample.supplement,probe.rows,44));
