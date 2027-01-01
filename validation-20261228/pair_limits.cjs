'use strict';
// Read numeric fields only. This does not replace the original audit or machine receipt.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),a=require('node:assert/strict');
function read(file){let b=fs.readFileSync(file);return JSON.parse(b[0]===31&&b[1]===139?zlib.gunzipSync(b):b)}
function fields(v,k){a(Array.isArray(v)&&v.length===k&&v.every(n=>Number.isSafeInteger(n)&&n>=0))}
function mask(x,y){return +(x>0)+2*(y>0)}
function agrees(x,y,j,w,z){return mask(x,y)===mask(w,z)&&mask(w,z)!==0&&((j>0)===(mask(x,y)===3))}
function old(r){
 let [u,v,x,y,i,j,w,z,n,bad]=r;
 if(!agrees(x,y,j,w,z)||Math.max(w,z)>n||n-w>z||x>u||u>w||y>v||v>z||j>Math.min(x,y,i)||i>Math.min(u,v))return false;
 let left=u-x,right=v-y,h=i-j;
 return h<=left+right&&left+right-Math.min(left,right,h)<=bad&&bad<=n&&i<=w-(n-z)&&u+v-i<=n&&u-i<=n-z&&v-i<=n-w
}
function full(r){
 fields(r,10);
 if(!old(r)||r.slice(0,6).some(x=>x>=2**31))return false;
 // Partition invalid targets into three disjoint groups.
 let [u,v,x,y,i,j,w,z,n,bad]=r,h=i-j;
 let lmin=Math.max(0,x-j-(u-i)),rmin=Math.max(0,y-j-(v-i));
 let dmax=h-lmin-rmin,dmin=Math.max(0,h-(x-j)-(y-j));
 let available=n-(u+v-i),invalid=u-x+v-y;
 return dmin<=dmax&&bad>=invalid-dmax&&bad-available<=invalid-dmin
}
function compact(r){
 fields(r,9);
 let [x,y,j,w,z,n,left,right,bad]=r;
 let overlap=w-(n-z),one=x-j,two=y-j;
 if(Math.max(w,z)>n||overlap<0||!agrees(x,y,j,w,z)||j>Math.min(x,y,overlap)||
    left>one||right>two||x>w||y>z||one>n-y)return false;
 let onlyL=n-z,onlyR=n-w;
 if(onlyL<left||onlyR<right)return false;
 const low=Math.max(0,one-onlyL)+Math.max(0,two-onlyR);
 const limit=overlap-j;
 const cap=one-left>limit-(two-right)?limit:one-left+two-right;
 return low<=cap&&bad>=low&&bad-cap<=n-y-one
}
function check(kind,d,r){
 if(kind!=='scope'){
   a(kind==='r118'||kind==='r120');
   let tar=(kind==='r118'?r.board:d.identity).observations,all=d.paired_queries;
   a(Array.isArray(tar)&&tar.length===all.length&&tar.length);
   for(let k=0;k<all.length;k++){
      fields(tar[k],6);fields(all[k],10);
      const sizes=all[k].slice(6);
      a.equal(all[k][1],mask(...sizes));
      a(full(tar[k].concat(sizes)))
   }
   return all.length
 }
 let history=r.target,reads=d.pdh_pair.reads,total=d.samples;
 a(total.length&&history.length===reads.length);
 let last=new Set(),idx=0;
 for(const [k,v]of total.entries()){
    fields([v.retry_bad],1);if(!k)a.equal(v.retry_bad,0);
    for(const bad of (v.retry_bad?[v.retry_bad,0]:[0])){
       let raw=reads[idx];fields(raw,5);a.equal(raw[0],k);
       let [x,y]=history[idx++].map(t=>new Set(t)),j=0,l=0,h=0;
       for(let t of x)if(y.has(t))j++;else if(last.has(t))l++;
       for(let t of y)if(!x.has(t)&&last.has(t))h++;
       a(compact([x.size,y.size,j,...raw.slice(1,4),l,h,bad]));
       last=new Set([...x,...y])
    }
 }
 a.equal(idx,history.length);return idx
}
function five(){
 let layouts=new Set(),counts=0;
 for(let n=0;n<9**5;n++){
   let k=n,X=0,Y=0,U=0,V=0,W=0,Z=0,fault=0;
   for(let j=0;j<5;j++){
     let left=k%3; k=Math.floor(k/3);
     let right=k%3;k=Math.floor(k/3);
     if(left)W|=1<<j;
     if(right)Z|=1<<j;
     if(left===2||right===2)fault|=1<<j;
     if(left===1)X|=1<<j;
     if(right===1)Y|=1<<j;
   }
   U=W&7;V=Z&7;X&=7;Y&=7;
   const size=b=>b.toString(2).replaceAll('0','').length;
   const row=[U,V,X,Y,U&V,X&Y,W,Z,W|Z,fault].map(size);
   if(agrees(X,Y,X&Y,W,Z))layouts.add(row.join(''));
   counts++
 }
 let bases=new Set([...layouts].map(s=>s.slice(0,9))),before=0,current=0,tests=0;
 for(let s of bases)for(let b=0;b<=Number(s[8]);b++){
   let row=[...s+b].map(Number);
   before+=+old(row);current+=+full(row);tests++;
   a.equal(full(row),layouts.has(s+b))
 }
 return [counts,layouts.size,tests,before,before-current,0,0]
}
function verify(n){
 let cases=0,accepted=0,early=0,partial=0,valid=0;
 for(let w=0;w<=n;w++)for(let z=n-w;z<=n;z++){
   const t=w+z-n;
   for(let x=+(w>0);x<=w;x++)for(let y=+(z>0);y<=z;y++)
   for(let j=Math.max(+(w*z>0),x+y-n);j<=Math.min(x,y,t);j++){
     for(let u=x;u<=w;u++)for(let v=y;v<=z;v++)for(let i=j;i<=Math.min(u,v,t);i++){
        let ok=new Set();
        if(u-i<=w-t&&v-i<=z-t){
           for(let aOnly=0;aOnly<=i-j;aOnly++)for(let bOnly=0;bOnly<=i-j-aOnly;bOnly++){
              let restA=x-j-aOnly,restB=y-j-bOnly;
              if(restA<0||restA>u-i||restB<0||restB>v-i)continue;
              const bad=i-j+(u-i-restA)+(v-i-restB);
              for(let f=0;f<=n-u-v+i;f++)ok.add(bad+f)
           }
        }
        for(let b=0;b<=n;b++){
          const row=[u,v,x,y,i,j,w,z,n,b];cases++;early+=+old(row);
          const match=full(row);a.equal(match,ok.has(b));accepted+=+match
        }
     }
     for(let l=0;l<=x-j;l++)for(let r=0;r<=y-j;r++){
        let ok=new Set();
        for(let onlyA=l;onlyA<=x-j;onlyA++)for(let onlyB=r;onlyB<=y-j;onlyB++){
          let mixed=x+y-2*j-onlyA-onlyB;
          if(onlyA>n-z||onlyB>n-w||mixed>t-j)continue;
          for(let f=0;f<=n-x-y+j;f++)ok.add(mixed+f)
        }
        for(let b=0;b<=n;b++){
          const match=compact([x,y,j,w,z,n,l,r,b]);partial++;
          a.equal(match,ok.has(b));valid+=+match
        }
     }
   }
 }
 return [n,cases,accepted,early-accepted,partial,valid]
}
if(require.main===module){
 if(process.argv.length===2){
   const published=read(path.join(__dirname,'pair_limits.json'));
   a.deepEqual(five(),published.fixed);
   a.deepEqual(Array.from({length:6},(_,i)=>verify(i+1)),published.enumerated);
   console.log('Synthetic count constraints verified',published.fixed)
 }else{
   const mode=process.argv[2];a.equal(process.argv.length,mode==='r120'?4:5);
   console.log('Numeric consistency only',check(mode,...process.argv.slice(3).map(read)))
 }
}
module.exports={full,compact,check}
