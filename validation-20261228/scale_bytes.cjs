'use strict';
// Reconstruct each packed lane from the requested logical entries. Then decode
// by scattering the bytes and expanding the ordered support to physical K128.
const A=require('node:assert/strict'),fs=require('node:fs'),p=require('node:path');
const sha=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const m=510,n=m*8192,at=m*24576,bytes=at+m*36;
const scales=[[124,125,126,127],[124,125,127,126]];
const H=[[1,1,1,1],[1,-1,1,-1],[1,1,-1,-1],[1,-1,-1,1]];
function positions(data,index){
 const sf=scales[index],off=24576*data.u,desc=at+data.u*36;
 const q=data.b;
 for(let row=0;row<128;row++){
    const v=(row+Math.floor(row/3)+data.u%7)%2?0x99:0x11;
    for(let s=0;s<64;s+=2){
       const lane=4*(row%8)+(s>>3)%4,reg=2*(s>>5)+(row>>3)%2;
       const i=512*(row>>4)+16*lane+4*reg+(s%8)/2;
       q[off+i]=v
    }
 }
 for(let col=0;col<64;col++){
    const sign=(Math.floor(col/4)+Math.floor(data.u/3))%2?-1:1;
    for(let k=0;k<128;k+=2){
       const lane=4*(col%8)+(k>>3)%4,reg=k>>5;
       const i=4096+512*(col>>3)+16*lane+4*reg+(k%8)/2;
       q[off+i]=H[col%4][reg]*sign>0?0x11:0x99
    }
 }
 for(let r=0;r<8;r++){
    const [a,b]=[[0,1],[0,2],[0,3],[1,2],[1,3],[2,3]][(data.u+r)%6];
    q.writeUInt32LE((a+4*b)*0x11111111,desc+4*r)
 }
 sf.forEach((x,j)=>q[desc+32+j]=x)
}
function build(index){
 const b=Buffer.alloc(bytes,0x11);
 for(let u=0;u<m;u++)positions({u,b},index);
 return b
}
function word(sf,sel){
 const a=sf.concat(sf);
 return [0,4,8,12].map(j=>{
   const q=(sel>>j)%16,v=a[q%8];
   return q>=8?(v>127?255:0):v
 })
}
function output(sf,a,b){
 const x=word(sf,a),y=word(sf,b);
 return H.map(row=>row.reduce((s,k,j)=>s+k*2**(x[j]+y[j]-248),0))
}
function selectors(){
 const z=[[127,127,127,127],...scales],hit=[0,0,0,0],pass=[0,0,0,0];
 const same=(a,b)=>a.every((v,i)=>v===b[i]);
 for(let u=0;u<=65535;u++){
    const r=z.map(x=>Number(same(word(x,u),x)));
    r.push(r[1]*r[2]);r.forEach((n,j)=>hit[j]+=n)
 }
 const ref=z.map(t=>output(t,0x3210,0x3210));
 // 4^4 effective maps, each with 16 independent choices of the equal source.
 const reps=[];
 for(let i=0;i<256;i++)reps.push((i&3)+(i&12)*4+(i&48)*16+(i&192)*64);
 for(const a of reps)for(const b of reps){
    const v=z.map((x,k)=>Number(same(output(x,a,b),ref[k])));
    v.push(v[1]*v[2]);v.forEach((ok,j)=>pass[j]+=ok*256)
 }
 A.deepEqual(hit,[4096,16,16,16]);A.deepEqual(pass,[16777216,2304,2304,256]);
 return {single:hit,both:pass,single_space:65536,paired_space:16777216}
}
function check(q,index,folder){
 const b=build(index),v=q.sets[index];
 A.deepEqual(v.sf,scales[index]);A.equal(sha(b),v.input);
 const name='set'+index;
 if(folder)A(b.equals(fs.readFileSync(p.join(folder,name+'.bin'))));
 const out=new Int16Array(n);let lo=0,hi=0,both=0;
 const delta={h:0,v:0,q0:0,c8x64:0};
 for(let i=0;i<m;i++){
   const off=i*24576,desc=at+i*36,meta=[];
   const rows=new Int8Array(16384),cols=new Int8Array(8192);
   for(let j=0;j<8;j++){
      const t=b.readUInt32LE(desc+4*j);
      A.equal((t&15)*0x11111111,t);
      const a=t&3,c=(t>>>2)&3;A(a<c);meta.push([2*a,2*c])
   }
   const sf=Array.from(b.subarray(desc+32,desc+36));A.deepEqual(sf,v.sf);
   for(let j=0;j<8192;j++){
      const z=b[off+j],r=(j>>9)%8,lane=(j>>4)%32,reg=(j>>2)%4;
      if(z!==17&&z!==153)throw Error('FP4 input');
      const sign=z===17?1:-1;
      for(let nib=0;nib<2;nib++){
         const t=(lane%4)*8+2*(j%4)+nib;
         if(j<4096){
            const row=16*r+(lane>>2)+8*(reg%2),k=32*(reg>>1)+t;
            const x=(k>>2)*8+meta[r][(k>>1)%2]+k%2;
            rows[row*128+x]=sign
         }else{
            const column=8*r+(lane>>2);
            cols[column*128+reg*32+t]=sign
         }
      }
   }
   const factor=sf.map(t=>2**(2*t-248)),fault=sf.map(t=>2**(sf[0]+t-248));
   const swap=word(sf,0x3200).map((x,h)=>2**(x+word(sf,0x3220)[h]-248));
   for(let r=0;r<128;r++)for(let c=0;c<64;c++){
       let y=0,bad=0,dual=0;
       for(let g=0;g<4;g++){
          let u=0;
          for(let k=32*g;k<32*g+32;k++)u+=rows[128*r+k]*cols[128*c+k];
          if(Math.abs(u)!==16)throw Error('basis product');
          y+=factor[g]*u;bad+=fault[g]*u;dual+=swap[g]*u
       }
       if(!y||y===bad)throw Error('broadcast undetected');
       if(y!==dual)both++;
       const tile=r>>4;
       if(tile%2){delta.v++;if(i%3!==2)delta.h++}
       else delta.c8x64++;
       if(tile%4!==3)delta.q0++;
       out[8192*i+64*r+c]=y;
       if(y<lo)lo=y;if(y>hi)hi=y
   }
 }
 A.deepEqual([lo,hi],v.units);A.deepEqual(delta,v.copies);A.equal(both,v.both_bad);A.equal(both,index*n);
 for(const j of [2,32768,65536]){
    const target=Buffer.alloc(4*n);
    for(let k=0;k<n;k++)target.writeFloatLE(out[k]*j/256,4*k);
    A.equal(sha(target),v.outputs[j]);
    if(folder)A(target.equals(fs.readFileSync(p.join(folder,name+'-'+j+'.f32'))))
 }
}
function verify(q,folder){
 A.equal(q.format,'e2m1-scale-test-1');A.equal(q.inputs,bytes);A.equal(q.words,n);A.equal(q.desc_offset,at);
 A.equal(q.gpu_runs,0);A.equal(q.qualified,null);A.equal(q.sets.length,2);
 A.deepEqual(q.selectors,selectors());check(q,0,folder);check(q,1,folder)
}
if(require.main===module){
 verify(JSON.parse(fs.readFileSync(p.join(__dirname,'scale_bytes.json'))),process.argv[2]);
 console.log('Two physical inputs and 25067520 FP32 words reproduced. CPU only.')
}
module.exports={build,selectors,verify,word};
