'use strict';
// Independent reference by scattering physical vector bytes to half-unit matrices.
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict'),C=require('node:crypto');
const {reconstruct}=require(fs.existsSync(path.join(__dirname,'panel_replay.cjs'))?'./panel_replay.cjs':'../public/panel_replay.cjs');
const H=v=>C.createHash('sha256').update(v).digest('hex');
const panels=510,words=panels*8192;
function nibble(q,allow2){
 const t=q&7;a(t===1||(allow2&&t===2));return q&8?-t:t
}
function decode(input,p){
 const A=new Int8Array(128*64),B=new Int8Array(64*128),shift=new Uint8Array(8),start=p*24576;
 const pos=24576*panels+p*36;
 for(let i=0;i<8;i++){
   const v=input.readUInt32LE(pos+i*4),t=v&15;
   a((t&3)<(t>>2));a.equal(0x11111111*t,v);shift[i]=t;
 }
 const scale=input.readUInt32LE(pos+32);
 a([0x7e7e7e7e,0x7f7f7f7f].includes(scale));
 for(let i=0;i<8192;i++){
   const value=input[start+i],k=i%4,reg=(i>>2)&3,lane=(i>>4)&31,part=(i>>9)&7;
   for(let n=0;n<=1;n++){
      const x=nibble(value>>(4*n)&15,i>=4096);
      if(i<4096){
        const r=16*part+(lane>>2)+8*(reg&1),u=32*(reg>>1)+8*(lane&3)+2*k+n;
        A[64*r+u]=x;
      }else{
        const col=8*part+(lane>>2),u=32*reg+8*(lane&3)+2*k+n;
        B[128*col+u]=x;
      }
   }
 }
 return {A,B,shift,scale}
}
function calculate(input){
 a.equal(input.length,panels*(24576+36));
 const dest=new Float32Array(words),short=new Float32Array(words);
 for(let p=0;p<panels;p++){
   const {A,B,shift,scale}=decode(input,p);
   const factor=scale===0x7e7e7e7e?0.25:1;
   for(let h=0;h<8;h++){
     const code=shift[h],bIndices=[];
     for(let k=0;k<128;k+=8)for(const col of [code&3,code>>2])bIndices.push(k+col*2,k+col*2+1);
     const selected=new Int8Array(64*64);
     for(let c=0;c<64;++c)for(let u=0;u<64;u++)selected[c*64+u]=B[128*c+bIndices[u]];
     for(let i=16*h;i<16*h+16;i++)for(let j=0;j<64;j++){
       let sum=0;
       for(let k=0;k<64;k++)sum+=A[i*64+k]*selected[j*64+k];
       const t=p*8192+64*i+j;
       a(sum!==0&&Math.abs(sum)<=128);
       short[t]=sum*factor*0.5;dest[t]=sum*factor*16384;
     }
   }
 }
 return [Buffer.from(short.buffer),Buffer.from(dest.buffer)]
}
function verify(doc){
 a.equal(doc.throughput,null);a.equal(doc.hardware,null);a.equal(doc.format,'six-numeric-1');
 a.equal(doc.words,words);a.equal(doc.ops,5440*6*65536*32768);a.equal(doc.layouts,2);
 a.deepEqual(doc.iterations,[2,65536]);a.equal(doc.matches,12*words);
 a.deepEqual(doc.cases.map(q=>q.slice(0,2)),[[0,false],[86079,true],[86089,true]]);
 for(const [index,mixed,hash,small,long] of doc.cases){
   const [raw,ref]=reconstruct(index);
   if(mixed){
      const v=new Float32Array(ref.buffer,ref.byteOffset,words);
      for(let p=0;p<panels;p+=2){
        raw.writeUInt32LE(0x7e7e7e7e,panels*24576+p*36+32);
        for(let k=8192*p;k<8192*(p+1);k++)v[k]*=0.25;
      }
   }
   a.equal(H(raw),hash);a.equal(H(ref),long);
   const [actual,full]=calculate(raw);a.equal(H(actual),small);a.equal(H(full),long);a(full.equals(ref))
 }
}
if(require.main===module){
 const p=JSON.parse(fs.readFileSync(path.join(__dirname,'six_numeric.json')));
 verify(p); console.log('Verified byte layouts, sparse integer dot products and reference words.')
}
module.exports={calculate,decode,verify};
