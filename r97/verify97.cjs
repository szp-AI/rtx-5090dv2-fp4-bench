'use strict';
// Independent scale-address and physical nibble check for both loop lengths.
const fs=require('node:fs'),sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const path=require('node:path'),ok=require('node:assert/strict'),same=ok.deepStrictEqual;
const range=n=>Array.from({length:n},(_,i)=>i),N=2040,words=4177920;
const h='51b59415060b98ffa5596ac4a73748adc4ce3cb51ee3e572c72a29803ab33130';
const raw=fs.readFileSync(path.join(__dirname,'witness97.json'));
same(sha(raw),h);
const planned=JSON.parse(raw);
const alpha=range(16).map(i=>Number.parseInt(i.toString(2),3)-20);
const symbol=range(510).flatMap(p=>range(4).map(j=>{
  const a=p%4*4,b=(p>>2)%16,c=p>>6;
  return [a,b,c,a^b^c].map(x=>alpha[x^j]);
}));
function check(){
 const q=planned.proof;same(q.alphabet,alpha);same(q.positions,N);
 same(sha(JSON.stringify(symbol)),q.series_hash);
 const mid=new Set(alpha.map(x=>x*2));
 for(const a of alpha)for(const b of alpha)same(mid.has(a+b),a===b);
 const hist=[0,0,0,0,0],mom=[0,0,0,0,0];
 const choose=[[1],[1,1],[1,2,1],[1,3,3,1],[1,4,6,4,1]];
 const bits=range(16).map(x=>x.toString(2).split('1').length-1);
 let samePanel=0;
 for(let t=0;t<N;t++){
   const c=Array(16).fill(0);
   for(let a=0;a<N;a++){
     let diff=0;
     for(let i=0;i<4;i++)if(symbol[t][i]!==symbol[a][i])diff|=1<<i;
     same(diff===0,t===a);ok(bits[diff]!==1);c[diff]++;
   }
   for(let x=0;x<16;x++)for(let y=0;y<16;y++){
     const changed=bits[x|y];
     hist[changed]+=c[x]*c[y];
     choose[4-changed].forEach((v,k)=>mom[k]+=c[x]*c[y]*v);
   }
   for(let i=0;i<4;i++)for(let j=0;j<4;j++){
     const a=symbol[(t&~3)+i],b=symbol[(t&~3)+j];
     const bad=symbol[t].filter((v,k)=>a[k]+b[k]!==2*v).length;
     if(i===(t&3)&&j===(t&3))same(bad,0);else{same(bad,4);samePanel++}
   }
 }
 same(samePanel,q.within_panel_all_four);same(hist,q.by_failed_inputs);same(mom,q.agreement_moments);
 same(hist.reduce((s,v)=>s+v,0)-N,q.wrong_source_pairs);same(q.device,false);same(q.timing_credited,false);
 return hist;
}
function verify(turn,coord){
 const data=Buffer.alloc(510*24576),desc=Buffer.alloc(510*36),short=Buffer.alloc(words*4),long=Buffer.alloc(words*4);
 const masks=[4,8,12,9,13,14],bvals=[2,1,10,9],value=[0,.5,1,1.5,2,3,4,6,0,-.5,-1,-1.5,-2,-3,-4,-6];
 let count=[0,0,0,0],changed=0;
 for(let p=0;p<510;p++){
   const base=p*24576;
   data.fill(34,base,base+4096);
   for(let j=0;j<8;j++)desc.writeUInt32LE(masks[(j+p)%6]*0x11111111,36*p+j*4);
   for(let j=0;j<4;j++)desc[p*36+32+j]=127+symbol[4*p+j][coord];
   for(let b=0;b<8;b++)for(let lane=0;lane<32;lane++){
      const col=b*8+(lane>>2),k=(p+col+b+turn)%4;
      const code=bvals[((p>>2)+(col>>1))%4];
      const off=base+(b+8)*512+16*lane+k*4;
      data.fill(17*code,off,off+4);
   }
 }
 const mixed=Buffer.alloc(words*4);
 const nib=(pos,shift)=>(data[pos+(shift>>1)]>>(4*(shift&1)))&15;
 for(let p=0;p<510;p++){
   const base=p*24576,scales=range(4).map(k=>2**(desc[p*36+32+k]-127));
   for(let i=0;i<8;i++){
     const mask=desc.readUInt32LE(36*p+i*4);
     for(let col=0;col<64;col++){
       let v=0,slot=-1,seen=0;
       for(let pair=0;pair<32;pair++){
          const pick=(mask>>>(2*(pair%2)))&3;
          for(let j=0;j<2;j++){
             const n=pair*2+j,k=(pair>>1)*8+2*pick+j;
             const ax=base+512*i+16*((n>>3)&3)+8*(n>>5);
             const bx=base+512*(8+(col>>3))+16*(4*(col&7)+((k>>3)&3))+4*(k>>5);
             const a=nib(ax,n&7),b=nib(bx,k&7);
             if(a!==2)throw Error('expected +1');
             if(b===0)continue;
             if(slot!==-1&&slot!==(k>>5))throw Error('stripe');
             slot=k>>5;
             v+=value[a]*value[b];seen++;
          }
       }
       if(seen!==16||Math.abs(v)!==8&&Math.abs(v)!==16)throw Error('nonzero stripe');
       count[slot]+=16;
       const one=v*scales[slot]**2;
       // Exercise the mutant by testing panel ownership directly.
       const wrong=p%3<2&&i<3&&slot<2,alt=wrong?v*scales[slot^1]**2:one;
       if(alt!==one)changed+=16;
       for(let row=i*16;row<i*16+16;row++){
          const t=4*((p*128+row)*64+col);
          short.writeFloatLE(one*2,t);long.writeFloatLE(one*65536,t);mixed.writeFloatLE(alt*65536,t);
       }
     }
   }
 }
 same(changed,planned.proof.two_warp_example.per_long_input);
 return {turn,coordinate:coord,words:count,changed,mutant:sha(mixed),hashes:[data,desc,short,long].map(sha)};
}
function replay(){
 same(planned.cases.length,16);
 for(let t=0;t<4;t++)for(let k=0;k<4;k++)same(verify(t,k),planned.cases[t*4+k]);
 return words*32;
}
if(require.main===module){
 console.log('R97 selection counts',check());
 if(process.argv[2]==='--replay')console.log('R97 physical result words',replay());
}
module.exports={check,verify,replay,symbol,planned};
