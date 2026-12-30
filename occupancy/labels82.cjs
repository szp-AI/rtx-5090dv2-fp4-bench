'use strict';
// Invert the two scalar labels and enumerate R82 lane addresses directly.
const assert=require('node:assert/strict');
const buf=require('node:fs').readFileSync(0);
const N=510*8192;
assert.equal(buf.length,5*N*4);
assert.equal(require('node:os').endianness(),'LE');
const f=new Float32Array(buf.buffer,buf.byteOffset,5*N);
const bits=new Uint32Array(buf.buffer,buf.byteOffset,5*N);
function unpack(y){
  const x=y*2;
  if(!Number.isInteger(x)||!x||Math.abs(x)>4096)throw Error('scalar');
  return x<0?4096+x:4095+x;
}
for(let i=0;i<N;i++){
  const a=unpack(f[3*N+i]), b=unpack(f[4*N+i]);
  // Invert t XOR (t << 1) by prefix parity, low bit first.
  const z=a^b^4096;
  let t=0;
  for(let k=0;k<13;k++)t|=((z^(t<<1))&(1<<k));
  if(t>=510||t*8192+(a^t)!==i)throw Error('address');
}
function enumerate(start,len,w){
  const count=Array.from({length:len},()=>[0,0,0]);
  const c=8/w;
  for(let warp=0;warp<8;warp++){
    const pos=Array.from({length:8},(_,j)=>Array.from({length:128},(_,k)=>{
      const lane=k>>2,h=k%4;
      const y=16*(Math.floor(warp/w)*w+Math.floor(j/c))+(lane>>2)+8*(h>>1);
      const x=8*((warp%w)*c+j%c)+2*(lane%4)+(h&1);
      return y*64+x;
    }));
    for(let i=0;i<8;i++)for(let j=i+1;j<8;j++)for(let t=0;t<N;t+=8192){
      let whole=len;
      for(let lane=0;lane<32;lane++){
        let vector=len;
        for(let k=4*lane;k<4*lane+4;k++){
          let h=0;
          for(;h<len;h++){
            const base=t+(start+h)*N;
            if(bits[base+pos[i][k]]!==bits[base+pos[j][k]])break;
            count[h][0]++;
          }
          vector=Math.min(vector,h);
        }
        for(let h=0;h<vector;h++)count[h][1]++;
        whole=Math.min(whole,vector);
      }
      for(let h=0;h<whole;h++)count[h][2]++;
    }
  }
  return count;
}
console.log(JSON.stringify([enumerate(0,3,2),enumerate(0,3,4),enumerate(3,2,2),enumerate(3,2,4)]));
