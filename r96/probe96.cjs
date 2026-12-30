'use strict';
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict');
const digest=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const file=fs.readFileSync(path.resolve(__dirname,'probe96.json'));
ok.equal(digest(file),'d6ce1ccd297b51d190583b603eb4e0740b375890fb5294a2744c5dd7a63639c6');
const record=JSON.parse(file),exp=[-3,-2,1,3];
function decode(){
  const inputs=Buffer.alloc(510*6144*4),meta=Buffer.alloc(510*36),out=Buffer.alloc(510*8192*4);
  const codes=[4,8,12,9,13,14],sf=new Set(),num=[0,0,0,0];
  const lut=[0,.5,1,1.5,2,3,4,6,0,-.5,-1,-1.5,-2,-3,-4,-6];
  for(let p=0;p<510;p++){
     const desc=36*p,base=6144*4*p;
     for(let row=0;row<8;row++){
        meta.writeUInt32LE(codes[(p+row)%6]*0x11111111,desc+row*4);
        inputs.fill(34,base+row*512,base+(row+1)*512);
     }
     for(let j=0;j<4;j++)meta[desc+32+j]=127+exp[(p+j)&3];
     sf.add(meta.readUInt32LE(desc+32));
     for(let col=0;col<64;col++){
        const stripe=(col+(col>>3)+p)&3, nibble=[2,1,10,9][((p>>2)+(col>>1))&3];
        for(let j=0;j<4;j++){
          const lane=4*(col%8)+j;
          inputs.writeUInt32LE(nibble*0x11111111,base+(8+(col>>3))*512+lane*16+stripe*4);
        }
     }
     // Scalar dot with four scale pairs. Matrix A is constant within
     // each set of sixteen rows. Reconstruct all stored positions.
     for(let r=0;r<8;r++)for(let c=0;c<64;c++){
        let result=0,seen=-1;
        const mask=meta.readUInt32LE(desc+4*r);
        for(let i=0;i<64;i++){
           const pick=(mask>>>(2*(i>>1)%4))&3;
           const t=8*(i>>2)+2*pick+(i&1);
           const av=(inputs.readUInt32LE(base+512*r+16*((i>>3)&3)+8*(i>>5))>>>(4*(i&7)))&15;
           const bv=(inputs.readUInt32LE(base+512*(8+(c>>3))+16*(4*(c&7)+((t>>3)&3))+4*(t>>5))>>>(4*(t&7)))&15;
           ok.equal(av,2);
           if(bv){
              const group=t>>5;
              ok(seen===-1||seen===group);seen=group;
              const mul=2**(meta[desc+32+group]-127);
              result+=2*(lut[av]*mul)*(lut[bv]*mul);
           }
        }
        ok(seen>=0&&Number.isFinite(result)&&result!==0);num[seen]+=16;
        for(let z=0;z<16;z++)out.writeFloatLE(result,4*(8192*p+(16*r+z)*64+c));
     }
  }
  const sample={samples:1,rounds:1,k128_steps:2,words:out.length/4,output:digest(out),panel:digest(inputs),descriptor:digest(meta),
     words_per_quarter:num,scale_words:[...sf].sort((a,b)=>a-b),device:false};
  ok.deepEqual(record.case,sample);
  return sample;
}
function alternatives(){
   let hist=[0,0,0,0,0],aliases=0;
   for(let sel=0;sel<4096;sel++){
      if([0,1,2,3].every(i=>((sel>>(3*i))&3)===i))aliases++;
   }
   for(let a=0;a<256;a++)for(let b=0;b<256;b++){
      let changes=0;
      for(let j=0;j<4;j++){
        const u=(a>>(2*j))&3,v=(b>>(2*j))&3;
        const any=u!==j||v!==j;
        for(let step=0;step<4;step++){
           const factor=k=>2**exp[(k+step)%4];
           ok.equal(factor(u)*factor(v)!==factor(j)**2,any);
        }
        changes+=+any;
      }
      hist[changes]++;
   }
   ok.deepEqual(hist,record.test.by_wrong_quarters);ok.equal(hist[0],1);ok.equal(aliases,16);
   ok.deepEqual([record.test.exponents,record.test.cases,record.test.unseen,record.test.hardware_verified],[exp,65536,0,false]);
   return hist;
}
if(require.main===module)console.log('All effective scale choices',alternatives(),'CPU words',decode().words);
module.exports={decode,alternatives};
