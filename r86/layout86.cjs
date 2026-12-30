'use strict';
// Scatter from lane registers into logical coordinates and grade against
// every scalar word, using only the two packed input buffers.
const path=require('node:path'),fs=require('node:fs'),hash=require('node:crypto'),ok=require('node:assert/strict');
const sha=v=>hash.createHash('sha256').update(v).digest('hex');
const read=f=>fs.readFileSync(path.join(__dirname,f));
const input=read('inputs86.json');
ok.equal(sha(input),'c74aa7d78d158cd4c48605ad9b024a03fc56ff66e0f0e5417b2f321b735d0739');
const record=JSON.parse(input),layout=JSON.parse(read('layout86.json'));
const G=510,PS=3*16*32*4*4,DS=36,mask=[4,8,12,9,13,14],LUT=[0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12];
function metadata(q,proof,index){
  ok.match(q.masks,/^[0-5]{4080}$/);ok.match(q.scales,/^[01]{510}$/);
  const v=Buffer.alloc(G*DS);
  let physical=0,r64=0,parts=[0,0,0,0,0];
  for(let i=0;i<G;i++){
    for(let block=0;block<8;block++){
       const m=mask[+q.masks[i*8+block]],l=m&3,h=m>>2;
       ok(l<h);v.writeUInt32LE(m*0x11111111,i*DS+block*4);
       const locations=Array.from({length:8},(_,n)=>+([l,h].includes(n>>1)));
       for(let cut=0;cut<8;cut+=4)parts[locations.slice(cut,cut+4).reduce((a,b)=>a+b)]+=256;
       for(let off=0;off<2;off++){
         ok.equal(locations.filter((v,k)=>k%2===off&&v).length,2);r64+=256;
       }
       physical+=256;
    }
    v.writeUInt32LE((126+Number(q.scales[i]))*0x01010101,i*DS+32);
  }
  ok.equal(sha(v),proof.input_sha256[1]);
  ok.equal(q.physical,physical);ok.equal(q.reordered,r64);ok.deepEqual(q.quarters,parts);
  ok.equal(q.out,proof.output_sha256);ok.equal(q.words,proof.words);ok.equal(q.rounds,proof.rounds);
  ok.equal(q.rounds,index===0?1:32768);ok.equal(q.words,128*64*G);
  return v;
}
function scatter(buf,desc,p,side){
  const width=p===0?8:4,size=side?64:128,logical=128*size;
  const out=Buffer.alloc(G*logical),seen=Buffer.alloc(G*logical);
  for(let t=0;t<G;t++)for(let group=0;group<8;group++){
    const flags=desc.readUInt32LE(t*DS+group*4),m=flags&15;
    if(!mask.includes(m)||flags!==m*0x11111111)throw Error('metadata');
    for(let lane=0;lane<32;lane++)for(let reg=0;reg<4;reg++){
       let offset=t*PS+4096*2*p+(8*side+group)*512+16*lane+reg*4;
       const w=buf.readUInt32LE(offset);
       if(p&&(w&0xc3c3c3c3)!==0)throw Error('padding');
       const row=side?group*8+(lane>>2):group*16+(lane>>2)+8*(reg%2);
       const first=((side?reg:reg>>1)*4+lane%4)*width;
       for(let j=0;j<width;j++){
          const raw=(w>>>(p?8*j+2:4*j))&15;
          let k=first+j;
          if(!side){
            if((raw&7)===0)throw Error('zero in stored A');
            if(p){
               const which=(m>>>(2*(k%2)))&3;
               k=(k>>1)*4+which;
            }else{
               const which=(m>>>((k&2)))&3;
               k=(k>>2)*8+2*which+(k&1);
            }
          }
          if(p)k=64*(p-1)+8*(k>>3)+2*(k&3)+((k>>2)&1);
          const pos=logical*t+128*row+k;
          if(!(pos>=0&&pos<out.length)||seen[pos]!==0)throw Error('duplicate');
          seen[pos]=1;out[pos]=raw;
       }
    }
  }
  return {out,seen};
}
function shape(buf,desc,side,target){
  const x=scatter(buf,desc,0,side),y=scatter(buf,desc,1,side),z=scatter(buf,desc,2,side);
  const check=Buffer.alloc(x.out.length);
  let count=0;
  for(let i=0;i<check.length;i++){
      if(y.seen[i]+z.seen[i]!==x.seen[i])throw Error('coverage');
      count+=x.seen[i];
      check[i]=y.out[i]+z.out[i];
  }
  ok.equal(count,G*8192);ok(check.equals(x.out));ok.equal(sha(check),target);
  if(!side)for(let i=0;i<check.length;i+=8){
      let n=0;
      for(let j=i;j<i+8;j+=2){
         const k=x.seen[j];if(k!==x.seen[j+1])throw Error('broken pair');n+=k;
      }
      if(n!==2)throw Error('wrong density');
  }
  const v=new Int8Array(check.length);
  for(let j=0;j<v.length;j++)v[j]=LUT[check[j]];
  return v;
}
function dots(A,B,q){
  const out=new Float32Array(128*64*G);
  let index=0;
  for(let tile=0;tile<G;tile++){
    const factor=q.rounds*(q.scales[tile]==='1'?0.5:0.125);
    for(let r=0;r<128;r++){
      const a=(tile*128+r)*128;
      for(let col=0;col<64;col++){
        let sum=0,b=(tile*64+col)*128;
        for(let i=0;i<128;i++)sum+=A[a+i]*B[b+i];
        out[index++]=sum*factor;
      }
    }
  }
  ok.equal(sha(Buffer.from(out.buffer)),q.out);return index;
}
function validate(home){
  let physical=0,reordered=0,bad=0,words=0,scalar=0;
  ok.equal(layout.device,false);ok.equal(layout.inputs,sha(input));ok.equal(layout.cases.length,9);
  for(const [i,q] of layout.cases.entries()){
     const proof=record.samples[i],desc=metadata(q,proof,i);
     physical+=q.physical;reordered+=q.reordered;words+=q.words;bad+=q.quarters[0]+q.quarters[4];
     if(home){
       const buf=fs.readFileSync(path.join(home,'case0'+i+'.bin'));
       ok.equal(buf.length,G*(PS+DS));ok(buf.subarray(G*PS).equals(desc));
       ok.equal(sha(buf.subarray(0,G*PS)),proof.input_sha256[0]);
       const A=shape(buf,desc,0,q.a),B=shape(buf,desc,1,q.b);
       scalar+=dots(A,B,q);
       console.log('scalar matrix and layout',i,scalar);
     }
  }
  ok.equal(physical,layout.physical);ok.equal(reordered,layout.reordered);ok.equal(words,layout.words);
  ok.equal(bad,layout.quarter_exceptions);ok.equal(scalar,home?words:0);
  return {physical,reordered,quarter_exceptions:bad,words,scalar};
}
if(require.main===module){
  ok([2,3].includes(process.argv.length));
  console.log('checked',validate(process.argv[2]));
}
module.exports={metadata,scatter,shape,dots,validate};
