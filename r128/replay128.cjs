'use strict';
// Rebuild all scheduled prefix bytes from the public synthetic weights without any native benchmark code.
// Only the rehearsal positions are accessed. These are host checks, with no device timing.
const fs=require('node:fs'), path=require('node:path'), A=require('node:assert/strict');
const H=()=>require('node:crypto').createHash('sha256');
const sha=x=>H().update(x).digest('hex');
const read=x=>fs.readFileSync(path.join(__dirname,x));
const root=fs.existsSync(path.join(__dirname,'../r107'))?'../':'../release/';
const file=x=>JSON.parse(read(x));
const sorted=u=>[...new Set(u)].sort((a,b)=>a-b);
const vec=(n,f)=>Array.from({length:n},(_,i)=>f(i));
const buf=v=>Buffer.from(v.buffer,v.byteOffset,v.byteLength);
const M=510, W=M*8192, STRIP=W/30, PAD=16384, guard=[0x96,0x69], F=[0,1,3,6];
A.equal(require('node:os').endianness(),'LE');
const pins={r107:'8b903a79e63ae64c95d1849681aa1c07bb023568d6088b9d3a936022c3b3ee55',
            r112:'17ca4e0cc840baaf00e33891dc7e24463c1488f9f589e503bb14a22f3b8ec883'};
for(const [which,key] of Object.entries(pins)){
  const prefix=root+which+'/', sum=read(prefix+'SHA256SUMS');
  A.equal(sha(sum),key);
  for(const line of String(sum).trim().split('\n')){
    const [h,f]=line.split('  ');
    A(/^[A-Za-z0-9._-]+$/.test(f));
    A.equal(sha(read(prefix+f)),h);
  }
}
function walsh(row){
  const a=[...row];
  for(let offset=1;offset<64;offset*=2){
    for(let x=0;x<64;x++)if((x&offset)===0){
      const b=a[x],c=a[x+offset];
      a[x]=b+c;a[x+offset]=b-c;
    }
  }
  return a;
}
function parity(k){
  let s=0;
  for(let i=0;i<6;i++)s^=(k>>i)&1;
  return s;
}
const chi=vec(64,r=>Uint8Array.from(vec(64,v=>parity(r&v))));
const slots=vec(64,i=>i).filter(i=>i>=6&&i!==8&&i!==16&&i!==32);
A.equal(slots.length,55);
const mask=2**26-1;
function signs(z,domain) {
  const a=(Math.imul(z,domain*2+3)+domain*153973)&mask;
  const b=(Math.imul(a^0x2345678,0x183def1)+domain)&mask;
  const out=new Uint8Array(64);
  out[5]=1;
  for(let k=0;k<26;k++){out[slots[k]]=(a>>>k)&1;out[slots[26+k]]=(b>>>k)&1}
  for(let k=0;k<3;k++)out[slots[52+k]]=parity(a>>>(6*k));
  return out;
}

const domain=read(root+'r114/domain114.json');
A.equal(sha(domain),'434f5f885c0219564c3bbd1877959860590328be42b261cc4f89b12ab5544749');
const seeds=JSON.parse(domain).inputs.map((x,i)=>({s:x.weights.map(walsh),
  nonce:file(root+'r107/decks107.json').decks[i].plan.nonce}));
const reference=file(root+'r114/timing114.json').rows;
const y=new Float32Array(W);
function values(side,id){
 const {nonce,s}=seeds[side];
 for(let m=0;m<510;m++){
    const z=(Math.imul(id*510+m,0x15739b1)+nonce)&mask;
    const col=signs(z,3);
    for(let a=0;a<2;a++){
        const row=signs(z,4+a),shift=(z>>>(a*6))&63;
        for(let u=0;u<64;u++)for(let v=0;v<64;v++){
           const sign=row[u]^col[v]^(a&&((v&3)===3));
           y[8192*m+4096*a+64*u+v]=s[a][u^v^shift]*(sign?-16384:16384);
        }
    }
 }
}
const pads=guard.map(x=>Buffer.alloc(32768,x)),scratch=new Float32Array(STRIP);
function prefix(groups,c){
  const h=H();
  for(let j=0;j<30;j++){
    h.update(pads[c]);
    const factor=Math.floor((j+1)*4096/31)/4096;
    for(const k of groups){
      const start=((k+j)%30)*STRIP;
      for(let n=0;n<STRIP;n++)scratch[n]=y[start+n]*factor;
      h.update(buf(scratch));
    }
  }
  return h.digest('hex');
}
const plan=file('cases128.json'),stats=file('replay128.json');
A.equal(stats.scope,'CPU rehearsal repeated');
A.equal(stats.binary,'9ed99e79cea7a9a5601bd955127c5a37b499190bd57f303ae29b8008f58b4dc8');
A.equal(stats.gpu,false);
A.equal(stats.rows.length,360);
A.deepEqual(stats.source,Object.fromEntries(['reads128.py','cover128.py','consume128.c','consume128.py','memory128.py'].map(p=>[p,sha(read(p))])));
const timings=[[],[]];let wins=0,volume=0;
for(let i=0;i<64;i++){
 const side=(i>>4)&1,id=16*(i>>5)+(i&15);
 values(side,id);
 A.equal(sha(buf(y)),reference[i].final);
 for(let k=i;k<360;k+=64){
   const slot=k%6,j=Math.floor(k/6);
   const extra=plan.plus[slot][j%4];
   const h=(plan.base[slot]+11*Math.floor(j/2)+(j%2)*15)%30;
   const v=extra?[h,(h+extra)%30]:[h];
   const bytes=60*PAD+4*W*v.length;
   const record=stats.rows[k],t=record.slice(-2);
   A(t.every(x=>Number.isSafeInteger(x)&&x>0));
   A.deepEqual(record,[k,side,id,...v,-1,(Math.floor(k/24)+k%6)%2,bytes,guard[j%2],prefix(v,j%2),...t]);
   t.forEach((x,j)=>timings[j].push(x));
   wins+=Number(t[0]<t[1]);volume+=bytes;
 }
}
A.equal(volume,plan.layout.total_bytes);
const [vector_ns,numpy_ns]=timings.map(x=>x.reduce((s,y)=>s+y,0));
const median_twice=timings.map(arr=>{arr.sort((a,b)=>a-b);return arr[179]+arr[180]});
console.log('CPU verified',volume,vector_ns,numpy_ns,median_twice,wins);
