'use strict';
const fs=require('node:fs'),path=require('node:path'),c=require('node:crypto'),ok=require('node:assert/strict');
const same=ok.deepEqual,read=k=>fs.readFileSync(path.resolve(__dirname,k)),sha=b=>c.createHash('sha256').update(b).digest('hex');
const root=fs.existsSync(path.resolve(__dirname,'../r101'))?'../':'../release/';
const {design}=require('./check104.cjs');
const n=4177920,half=n/2;
function marker(i){return i-half+Number(i>=half)}
function inputs(sign){
 const a=new Float32Array(n);
 for(let i=0;i<n;i++)a[i]=sign*marker(i)*0.25;
 return sha(a);
}
function symbol(v,t,r){
  let k=0;
  for(let j=0;j<6;j++){
     const x=v%r;v=(v-x)/r;
     if(j===t)return x;
     k+=x;
  }
  return (6*r-k)%r;
}
function basis(t){
 const a=new Int16Array(n),delta=[-3,-2,1,-1,2,3];
 const b=new Int16Array(32640);
 for(let i=0;i<32640;i++)b[i]=7*symbol(i,t,6);
 let j=0;
 for(let r=0;r<65280;r++){
    const h=42*symbol(r,t,8)-168+delta[symbol(r>>4,t,6)];
    const col=(r>>7)*64;
    for(let k=0;k<64;k++)a[j++]=h+b[col+k];
 }
 same(j,n);
 return a;
}
function outputs(v,rounds){
 const z=new Float32Array(n),b=new Float32Array(n),c=new Float32Array(n);
 for(let i=0;i<n;i++){
   const q=2*v[i]*rounds,word=marker(i);
   z[i]=.25*q;b[i]=.25*(q+word);c[i]=.25*(q-word);
   if(2*(b[i]-c[i])!==word||2*(b[i]+c[i])!==q||!word||!q)throw Error('loss');
 }
 return [sha(z),sha(b),sha(c)];
}
function run(){
 const r=JSON.parse(read('labels104.json')),old=JSON.parse(read(root+'r101/route101.json')),p=design();
 same(new Uint32Array(Uint8Array.from([1,0,0,0]).buffer)[0],1);
 same([r.device_run,r.credit,r.zero_excluded,r.code_range],[false,0,true,[-half,half]]);
 same(r.signs,[0,1,-1]);same(r.input_digests,[inputs(1),inputs(-1)]);
 same(r.max_quarter_units,half+65536*old.proof.abs_bound);ok(r.max_quarter_units<2**24);
 const args={};
 for(const k of ['carry','scalar']){
   const lengths=p.tags.filter(t=>p.functions[t]===k).flatMap(t=>p.arguments[t].map(x=>x[0]));
   args[k]=Array.from(new Set([1,...lengths])).sort((a,b)=>a-b);
 }
 same(r.sizes,args);same(r.lengths,args.carry);
 same(r.coordinates.length,28);
 const unique=new Set();
 for(let j=0;j<7;j++){
   const v=basis(j),expected=r.lengths.map(r=>outputs(v,r));
   for(let segment=0;segment<4;segment++){
      let i=segment*7+j;
      same(r.coordinates[i],[segment,j,expected]);
      same(old.samples[i].hashes.slice(2),[expected[0][0],expected.at(-1)[0]]);
      unique.add(old.samples[i].hashes[0]);
   }
 }
 same(unique.size,28);
 same(r.reference_words,28*n*3*r.lengths.length);
 console.log('Rebuilt',r.lengths.length*7*3,'distinct sign/length/position matrices. Verified all',r.coordinates.length,'input groups.');
}
if(require.main===module)run();
module.exports={marker,basis,outputs};