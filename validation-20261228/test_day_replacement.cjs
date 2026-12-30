'use strict';
const d=require('./day_replacement.cjs'),a=require('node:assert/strict');
function small(){
 let total=0;
 for(let n=1;n<=6;n++)for(let key=0;key<3**n;key++){
   let t=[],cnt=[0];
   for(let j=1;j<=n;j++){
      const c=Math.floor(key/(3**(j-1)))%3;
      cnt.push(cnt.at(-1)+c);
      for(let z=0;z<c;z++)t.push(j)
   }
   const e=d.envelope(t,n);
   for(let k=0;k<e.length;k++){
      let high=0;
      for(let l=0;l<=n;l++)for(let r=l+1;r<=n;r++)if(cnt[r]-cnt[l]<=k)high=Math.max(high,r-l);
      a.equal(high,e[k])
   }
   for(const c of [4,7,19]){
      const best=[0];
      for(let w=1;w<=n;w++){
         let q=best[w-1];
         for(let i=w;i<=n;i++)q=Math.max(q,Math.floor(w*c/17)-cnt[i]+cnt[i-w]);
         best.push(q)
      }
      for(let k of [0,1,2,4,9]){
         let w=best.findIndex(x=>x>=k);
         const exp=w<0?[null,best[n],null]:[w,w?best[w-1]:null,best[w]];
         a.deepEqual(d.capBlock(e,k,BigInt(c),17n),exp);total++;
      }
   }
 }
 a.equal(total,16380);
 return total
}
console.log('All event gaps and minimum widths checked:',small())
