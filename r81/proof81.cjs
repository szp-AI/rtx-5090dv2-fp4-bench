'use strict';
// Independent verifier. For any lower endpoint, the strongest bound on each
// event is from one of the two simple paths around a six-event ring.
const a=require('node:assert/strict'),crypto=require('node:crypto');
function step(anchor,l,u){
 const ans=anchor.slice();
 for(let base=0;base<6;base++){
   let value=anchor[base],i=base;
   for(let j=0;j<6;j++){
     value+=i===5?-u[5]:l[i];i=(i+1)%6;
     ans[i]=Math.max(ans[i],value);
   }
   value=anchor[base];i=base;
   for(let j=0;j<6;j++){
     i=(i+5)%6;value+=i===5?l[5]:-u[i];
     ans[i]=Math.max(ans[i],value);
   }
 }
 for(let i=0;i<6;i++){
    const q=i===5?ans[5]-ans[0]:ans[i+1]-ans[i];
    a(l[i]<=q&&q<=u[i]);
 }
 return ans;
}
function limits(v){
 const l=v[3],u=v[4];
 const left=l[0]+l[1]+l[3]+l[4],right=u[0]+u[1]+u[3]+u[4];
 const min=Math.max(l[5]-right,l[2]),max=Math.min(u[5]-left,u[2]);
 a(min<=max);return [min,max];
}
const flip=v=>[v[4],v[3],v[2],v[1],v[0],v[5]];
function endpoints(rows,left,right,kind,latest){
 const z=[],last=kind==='last',prior=Array(6).fill(last?right:left);
 for(let j=0;j<rows.length;j++){
   const i=last?rows.length-1-j:j,[t,d,w,l,u]=rows[i];
   let q;
   if(last){
     const x=[-Math.min(w,prior[4]),-right,-prior[2],-right,-prior[0],-right];
     q=step(x,flip(l),flip(u)).reverse().map(v=>-v);
   }else{
     const x=[Math.max(t,prior[1]),left,prior[3],left,Math.max(d,prior[5]),left];
     const [s,h]=limits(rows[i]);
     if(kind==='minimum'){
       x[3]=Math.min(latest[i][3],step(x,l,u)[2]+h);
       q=step(x,l,u);
     }else if(kind==='maximum'){
       const low=l.slice(),high=u.slice();low[2]=high[2]=s;
       q=step(x,low,high);
     }else q=step(x,l,u);
   }
   z[i]=q;for(let k=0;k<6;k++)prior[k]=q[k];
 }
 return z;
}
function certify(rows,left,right,z){
 const hash=crypto.createHash('sha256'),b=Buffer.alloc(48);
 let span=right-left,interior=0;
 for(let i=0;i<rows.length;i++){
   const [t,d,h,l,u]=rows[i],x=z[i];
   a(t<=x[0]&&x[0]>=left&&d<=x[4]&&x[5]<=h&&x[5]<=right);
   for(let j=0;j<6;j++){
     a(Number.isSafeInteger(x[j])&&x[j]>=0);
     const v=j===5?x[5]-x[0]:x[j+1]-x[j];
     a(v>=0&&v>=l[j]&&v<=u[j]);
     if(i&&j%2===0)a(z[i-1][j+1]<=x[j]);
     b.writeBigInt64LE(BigInt(x[j]),8*j);
   }
   if(i&&z[i-1][3]<x[2])interior++;
   hash.update(b);span-=x[3]-x[2];
 }
 a(Number.isSafeInteger(span)&&span>=0);
 return {outside_ps:span,interior,sha:hash.digest('hex')};
}
function verify(rows,left,right,v){
 const first=endpoints(rows,left,right,'first'),last=endpoints(rows,left,right,'last');
 for(const [k,z] of [['first',first],['last',last]])a.deepEqual(v[k],certify(rows,left,right,z));
 for(let k of ['minimum','maximum']){
    const z=endpoints(rows,left,right,k,last);
    a.deepEqual(v[k],certify(rows,left,right,z));
 }
 let ub=right-left;
 const cap=rows.map((q,k)=>{
   a(first[k].every((x,j)=>x<=last[k][j]));
   const [lo,hi]=limits(q);ub-=lo;return hi;
 });
 // A valid nonoverlapping certificate and a matching schedule establish
 // equality. No optimization routine from the other implementation is used.
 let bound=0,cursor=-1;
 for(const [i,k,w] of v.path){
   a(Number.isInteger(i)&&Number.isInteger(k)&&i>=cursor&&k>i&&k<=rows.length);
   let q=(k===rows.length?right:first[k][2])-(i<0?left:last[i][3]);
   for(let j=i+1;j<k;j++)q-=cap[j];
   a(q>0&&q===w);bound+=q;cursor=k;
 }
 a.equal(bound,v.minimum.outside_ps);a.equal(ub,v.maximum.outside_ps);
 a(bound<=ub);
 return {first,last,cap};
}
module.exports={step,verify,certify};
