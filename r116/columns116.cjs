'use strict';
// Build packed K128 and both padded K64 images in a separate implementation.
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict');
const hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const read=f=>JSON.parse(fs.readFileSync(path.join(__dirname,f)));
const root=fs.existsSync(path.join(__dirname,'../r101'))?'..':'../release';
const q=read(root+'/r101/route101.json'),same=ok.deepStrictEqual;
const count=4177920,mask=[4,8,12,9,13,14],mag=[0,1,2,3,4,6,8,12];
const rang=n=>Array.from({length:n},(_,i)=>i);
const nibble=u=>{let v=mag.indexOf(Math.abs(u));ok(v>=0);return v|(u<0?8:0)};
function book(n,base){
  const b=Buffer.alloc(7*n);
  for(let j=0;j<n;j++){
     let u=j,sum=0;
     for(let k=0;k<6;k++){
        let z=u%base;u=Math.trunc(u/base);b[7*j+k]=z;sum+=z;
     }
     same(u,0);b[7*j+6]=(base-sum%base)%base;
  }
  for(let t=0;t<7;t++){
     const seen=new Set();
     for(let i=0;i<n;i++){
        let v=0;for(let k=0;k<7;k++)if(t!==k)v=v*base+b[7*i+k];
        seen.add(v);
     }
     same(seen.size,n);
  }
  return b;
}
const sizes=[[65280,8],[32640,6],[4080,6]];
const [rows,cols,indices]=sizes.map(s=>book(...s));
const codes=sizes.map(([n,b],i)=>[n,b,hash([rows,cols,indices][i])]);
function left(a){
  const lead=[[12,8,6,2],[12,6,2,1],[8,3,2,1],[3,2,1,1],[1,-1,1,-1]];
  const first=a<=4?lead[a].map(x=>a===4?x:-x):lead[8-a];
  return [...first,1,1,2,3,1,1,2,3,1,1,1,1];
}
function right(b){
  return [6,Math.min(4,b),b>4?1:0].flatMap(x=>Array(8).fill(x)).concat([-1,-1,-1,0,0,0,1,2]);
}
const abs=[],alphabet=[],delta=[-3,-2,1,-1,2,3];
let bound=0;
for(let a of rang(8))for(let b of rang(6))for(let m of rang(6)){
   const u=left(a),v=right(b),c=mask[m];
   let z=0,h=0;
   for(let pos=0;pos<32;pos++){
      const pair=(pos>>1)&3;
      if(pair===(c&3)||pair===(c>>2)){
          const term=u[(pos>>3)*4+(pair===(c&3)?0:2)+(pos&1)]*v[pos];
          z+=term;h+=Math.abs(term);
      }
   }
   same(z,42*(a-4)+7*b+delta[m]);ok(z!==0);
   abs.push(h);alphabet.push(z);bound=Math.max(bound,h);
}
same(new Set(alphabet).size,288);ok(bound*65536<2**24);
const possible=65280n*32640n*4080n;
same(q.proof,{codes,alphabet,abs_bound:bound,steps:65536,source_triples:String(possible),
 wrong_per_output:String(possible-1n),one_missing:true,minimum_changed_coordinates_per_group:2,
 groups:4,parameters:[1,32768],earned_ops:0});
same([q.words,q.device,q.samples.length],[56*count,false,28]);
function table(segment,isA,t,sg=1){
   const v=(isA?left:right)(t),width=v.length;
   const flat=Array(width*4).fill(isA?1:0);
   flat.splice(width*segment,width,...v.map(x=>sg*x));
   const shuffled=[];
   for(let g=0;g<16;g++)for(let bit of [0,1])for(let i=0;i<width/8;i++)
      shuffled.push(flat[g*width/4+2*i+bit]);
   return [flat,shuffled.slice(0,flat.length/2),shuffled.slice(flat.length/2)].map((nums,z)=>{
       const size=z?4:8;
       return rang(nums.length/size).map(j=>{
          let w=0;
          for(let k=0;k<size;k++)w|=nibble(nums[size*j+k])<<(z?2+k*8:k*4);
          if(z)ok((w&0xc3c3c3c3)===0);
          return w>>>0;
       });
   });
}
const fingerprints=([x,d,s,l])=>[x,d,s,l].map(v=>hash(v));
function replay(segment,i,signs){
   const x=new Uint32Array(510*6144),d=new Uint32Array(510*9),s=new Float32Array(count),l=new Float32Array(count);
   const a=rang(8).map(k=>table(segment,true,k)),b=[1,-1].map(sg=>rang(6).map(k=>table(segment,false,k,sg)));
   let lo=Infinity,hi=-Infinity,peak=0;
   for(let panel=0;panel<510;panel++){
       const ar=128*panel,br=64*panel;
       d[9*panel+8]=0x7f7f7f7f;
       for(let m=0;m<8;m++)d[9*panel+m]=mask[indices[7*(panel*8+m)+i]]*0x11111111;
       for(let block=0;block<16;block++)for(let lane=0;lane<32;lane++){
           let k=6144*panel+block*128+lane*4,rr=lane>>2,w=lane&3;
           for(let reg=0;reg<4;reg++){
              let q=block<8?
                a[rows[7*(ar+16*block+rr+8*(reg&1))+i]]:
                b[signs[(block-8)*8+rr]<0?1:0][cols[7*(br+8*(block-8)+rr)+i]];
              let offset=block<8?w+4*(reg>>1):w+4*reg;
              for(let plane=0;plane<3;plane++)x[k+reg+plane*2048]=q[plane][offset];
           }
       }
       for(let u=0;u<128;u++){
          const row=rows[7*(ar+u)+i],m=indices[7*(8*panel+(u>>4))+i];
          for(let v=0;v<64;v++){
              const col=cols[7*(br+v)+i],pos=8192*panel+64*u+v,t=(row*6+col)*6+m;
              const y=alphabet[t]*signs[v];lo=Math.min(lo,y);hi=Math.max(hi,y);peak=Math.max(peak,abs[t]);
              s[pos]=0.5*y;l[pos]=16384*y;
          }
       }
   }
   return {segment,index:i,hashes:fingerprints([x,d,s,l]),bound:peak,observed:[lo,hi]};
}
function signature(style,i){
 const history=[1];
 if(style==='walsh'){
    for(let k=1;k<64;k*=2)history.push(...history.map(q=>(i&k)?-q:q));
    return history;
 }
 return rang(64).map(j=>{
    if(style==='five')return i&(1<<(j%5))?-1:1;
    if(style==='two')return Math.floor(i/7)&(1<<(j%2))?-1:1;
    return 1;
 });
}
function samePanel(x,y,panel){
  for(let i=0;i<128;i++)if(rows[(128*panel+i)*7+x]!==rows[(128*panel+i)*7+y])return false;
  for(let j=0;j<64;j++)if(cols[(64*panel+j)*7+x]!==cols[(64*panel+j)*7+y])return false;
  return true;
}
function coverage(){
  const variants={};let old=0,oldSame=0;
  for(const style of ['plain','two','five','walsh']){
    const tags=rang(28).map(i=>signature(style,i)),bins=Array(65).fill(0);
    let missed=0,matching=0;
    for(let i=0;i<28;i++)for(let j=0;j<28;j++)if(i!==j){
      const distance=tags[i].filter((x,k)=>x!==tags[j][k]).length;
      bins[distance]++;
      for(let u=0;u<510;u++){
        if(distance)continue;
        if(samePanel(i%7,j%7,u)){
          missed++;matching+=Number(i%7===j%7);
          if(style==='plain'&&(((Math.floor(i/7)^Math.floor(j/7))>>(u%2))&1)===0){
            old++;oldSame+=Number(i%7===j%7);
          }
        }
      }
    }
    const distances=bins.map((n,h)=>[h,n]).filter(z=>z[1]);
    variants[style]={distances,missed,matched_symbol_missed:matching,min_fixed_metadata_words:128*distances[0][0],
       min_replaced_metadata_words:128*Math.min(distances[0][0],64-distances.at(-1)[0])};
  }
  for(let v of delta)for(let w of delta){
     ok(!((v-w)%7===0&&(v+w)%7===0));
  }
  return {variants,alternating_panel:{missed:old,matched_symbol_missed:oldSame},placements:385560,
       matched_symbol:42840,words_per_panel:8192};
}
function verify(){
  const input=read('columns116.json');
  const data={parent:hash(fs.readFileSync(path.join(__dirname,root,'r105/SHA256SUMS'))),chosen:'walsh',
       coverage:coverage(),device:false,single_device_reading:null};
  for(const name of ['five','walsh']){
    const samples=rang(28).map(i=>replay(Math.floor(i/7),i%7,signature(name,i)));
    data[name]={samples,words:56*count,unique:rang(4).map(j=>new Set(samples.map(r=>r.hashes[j])).size)};
  }
  same(data,input);
  return data;
}
if(require.main===module){
   const data=verify();
   console.log('R116 two wire encodings',data.five.words+data.walsh.words,data.coverage.placements,data.coverage.variants.walsh);
}
module.exports={signature,coverage,replay,verify,rows,cols,indices,alphabet};
