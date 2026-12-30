'use strict';
// Scalar emulation from lane-owned packed words. No CUDA imports.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),a=require('node:assert/strict');
const read=k=>fs.readFileSync(path.join(__dirname,k));
const sha=v=>crypto.createHash('sha256').update(v).digest('hex');
const mask=0x80808080;
function diff(x,y){return ((x+mask-y)^mask)>>>0;}
function dot(x,y,signedX,signedY){
 let q=0;
 for(let n=0;n<32;n+=8){
    const r=(x>>>n)&255,s=(y>>>n)&255;
    q+=(signedX?(r<<24)>>24:r)*(signedY?(s<<24)>>24:s);
 }
 return q;
}
function algebra(){
 let count=0;
 for(let i=0;i<4;i++)for(let j=0;j<4;j++){
    const [q,r,s,t]=[0,1,2,3].map(k=>+(k===i));
    const [e,f,g,h]=[0,1,2,3].map(k=>+(k===j));
    const v=[(q+t)*(e+h),(s+t)*e,q*(f-h),t*(g-e),(q+r)*h,(s-q)*(e+f),(r-t)*(g+h)];
    const [A,B,C,D,E,F,G]=v;
    a.deepEqual([A+D+G-E,C+E,B+D,A+C+F-B],[q*e+r*g,q*f+r*h,s*e+t*g,s*f+t*h]);count+=4;
 }
 let pairs=0;
 for(let b of [0,8,16,24])for(let x=1;x<128;x++)for(let y=1;y<128;y++){
   const p=((0x7f7f7f7f&~(255<<b))|(x<<b))>>>0,q=((0x7f7f7f7f&~(255<<b))|(y<<b))>>>0;
   a.equal(((p+q)>>>b)&255,x+y);a.equal(diff(p,q),((x-y&255)<<b)>>>0);pairs++;
 }
 a.equal(dot(0xfefefefe,0xfefefefe,false,false)*8192,2114060288);
 return {coefficients:count,packed_pairs:pairs,signed_limit:2114060288,partial_max:64*254*254,full_max:65536*127*127};
}
function buildPanel(i,steps,want){
 const rows=i?256:160,flat=new Uint8Array(rows*steps*128);
 const checksum=crypto.createHash('sha256'),live=Buffer.alloc(rows*128);
 for(let n=0;n<steps;n++){
   for(let row=0;row<rows;row++)for(let col=0;col<128;col++){
      const k=n*128+col,seed=((row+1)*(k+19+7*i)*23)^((k+1)*(k+29)+row*row*(13+i))^((k/7|0)+97*i);
      const b=row<2?1+126*((row+i+(k>>6))&1):1+seed%127;
      live[row*128+col]=b;
      const h=(col%16)>>2,lane=4*(row%8)+h,q=col>>5,step=4*n+q;
      let ix;
      if(i){
         const group=row>>6,segment=(row>>4)%4,w=2*((col>>4)&1)+((row>>3)&1);
         ix=(((group*(4*steps)+step)*4+segment)*32+lane)*16+w*4+col%4;
      }else{
         const group=row/80|0,segment=(row>>3)%10,w=(col>>4)&1;
         ix=(((group*(4*steps)+step)*10+segment)*32+lane)*8+w*4+col%4;
      }
      a.equal(flat[ix],0);flat[ix]=b;
   }
   checksum.update(live);
 }
 a.equal(checksum.digest('hex'),want);
 return new Uint32Array(flat.buffer);
}
function placement(){
 const slots=Buffer.alloc(6*40960),known=new Set();
 for(let block=0;block<2;block++)for(let w=0;w<8;w++)for(let lane=0;lane<32;lane++){
   for(let c=0;c<4;c++)for(let j=0;j<5;j++)for(let h=0;h<4;h++){
      const row=80*block+40*(c&1)+8*j+2*(lane&3)+(h&1);
      const col=64*(w>>1)+16*(w&1)+32*(c>>1)+(lane>>2)+8*(h>>1);
      const k=row*256+col;
      a(k<40960&&!known.has(k));known.add(k);slots.set([block,w,lane,c,j,h],6*k);
   }
 }
 a.equal(known.size,40960);return sha(slots);
}
function emulate(note){
 a.deepEqual(algebra(),note.algebra);a.equal(placement(),note.positions);
 const n=note.steps;a.equal(n,17);
 const A=buildPanel(0,n,note.panels[0]),B=buildPanel(1,n,note.panels[1]);
 const sums=new Int32Array(512*5*4*7),history=new Uint32Array(512*16);
 const out=new Uint32Array(40960+4096),lo=new Uint32Array(512),hi=new Uint32Array(512);
 let multiplies=0;
 for(let k=0;k<n;k++){
    lo.fill(0);hi.fill(0);
    for(let worker=0;worker<512;worker++){
       const block=worker>>8,lane=worker&31,w=(worker>>5)&7,wr=block,wc=w>>1,split=w&1;
       const baseA=wr*n*4*320,baseB=wc*n*4*128+split*32;
       for(let j=0;j<5;j++)for(let h=0;h<4;h++){
          const p=((worker*5+j)*4+h)*7;
          for(let u=0;u<16;u++){
             const iter=k*4+(u>>3),sub=(u&4)>>2;
             const li=4*(lane>>2)+(u&3),ri=4*(2*(lane&3)+(h&1))+(u&3);
             const i=(baseB+iter*128+li)*4+sub*2+(h>>1);
             const t=(baseA+iter*320+32*j+ri)*2+sub;
             const x0=B[i],x1=B[i+1024],x2=B[i+256],x3=B[i+1280];
             const y0=A[t],y1=A[t+320],y2=A[t+1280],y3=A[t+1600];
             sums[p]+=dot(x0+x3,y0+y3,false,false);
             sums[p+1]+=dot(x2+x3,y0,false,false);
             sums[p+2]+=dot(x0,diff(y1,y3),false,true);
             sums[p+3]+=dot(x3,diff(y2,y0),false,true);
             sums[p+4]+=dot(x0+x1,y3,false,false);
             sums[p+5]+=dot(diff(x2,x0),y0+y1,true,false);
             sums[p+6]+=dot(diff(x1,x3),y2+y3,true,false);
             multiplies+=28;
          }
          const v0=sums[p]+sums[p+3]+sums[p+6]-sums[p+4];
          const v1=sums[p+2]+sums[p+4],v2=sums[p+1]+sums[p+3];
          const v3=sums[p]+sums[p+2]+sums[p+5]-sums[p+1];
          const row=80*wr+8*j+2*(lane&3)+(h&1),col=wc*64+split*16+(lane>>2)+8*(h>>1);
          const at=row*256+col;
          out[at]=v0;out[at+40*256]=v1;out[at+32]=v2;out[at+40*256+32]=v3;
          (h&1?hi:lo)[worker]^=v0^v1^v2^v3;
       }
    }
    for(let i=0;i<512;i++){
       const send=j=>j&4?lo[j]:hi[j];
       const fold=send(i^4)^(i&4?hi[i]:lo[i]);
       const ix=(k&15)*512+i,old=history[ix];
       history[ix]=((old<<13)|(old>>>19))^fold;
    }
    for(let i=0;i<512;i++)if(!(i&32)){
       const l=i&31,g=(i>>6)&7,pos=((l&3)*2+((l>>2)&1))*4+(l>>3),ix=(k&15)*512+i;
       out[40960+(k&15)*256+32*g+pos]=history[ix]^history[ix+32];
    }
    a.equal(sha(Buffer.from(out.buffer)),note.prefixes[k]);
 }
 a.equal(multiplies*8,note.mac*7);
 return multiplies;
}
if(require.main===module){
 const note=JSON.parse(read('witness84.json'));
 console.log('Verified all',note.steps,'prefixes,',emulate(note),'physical byte products vs',note.mac,'direct products');
}
module.exports={algebra,placement,emulate};
