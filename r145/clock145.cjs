'use strict'
// Independently solve upper bounds for all directed vertex pairs, using integer ps.
const ok=require('node:assert/strict'),crypto=require('node:crypto'),fs=require('node:fs'),path=require('node:path')
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r144'))?'..':'../release')
const device=require(root+'/r143/timeline143.cjs')
const nat=x=>Number.isSafeInteger(x)&&x>=0
function solve(rows,p,anchors,epsilon){
 const A=Array.from({length:26},(_,k)=>{const row=new Float64Array(26).fill(Infinity);row[k]=0;return row})
 function limit(a,b,n){if(A[a][b]>n)A[a][b]=n}
 function interval(a,b,t){
    limit(a,b,(1000+epsilon)*t+2e6)
    limit(b,a,Math.min(0,2e6-(1000-epsilon)*t))
 }
 // S=0, J=1, then four lanes per event type.
 const U=k=>2+k,B=k=>6+k,K=k=>10+k,Z=k=>14+k,D=k=>18+k,X=k=>22+k
 interval(0,1,p[0]);limit(0,B(0),0)
 for(let j=0;j<4;j++){
   const [from,through,len,remain]=p[1][j]
   const [up,early,work,late,down,span]=rows[j].slice(8)
   ok.equal(work,len)
   interval(U(j),B(j),up);interval(B(j),K(j),early);interval(K(j),Z(j),work)
   interval(Z(j),D(j),late);interval(D(j),X(j),down);interval(U(j),X(j),span)
   interval(0,K(j),from);interval(0,Z(j),through);interval(Z(j),1,remain)
   if(j){limit(U(j),B(j-1),0);limit(D(j),X(j-1),0)}
 }
 limit(K(2),Z(0),0);limit(K(3),Z(2),0);limit(1,Z(1),0);limit(1,Z(3),0)
 for(let k=0;k<26;k++){
   const pivot=A[k]
   for(let i=0;i<26;i++){
     const v=A[i],edge=v[k]
     if(edge===Infinity)continue
     for(let j=0;j<26;j++){
        const candidate=edge+pivot[j]
        if(candidate<v[j])v[j]=candidate
     }
     if(v[i]<0)throw Error('cycle')
   }
 }
 if(!anchors)return
 const x=A.map(row=>row.reduce((v,dt,j)=>Math.max(v,anchors[j]-dt),0))
 ok(x.every(nat))
 const y=[]
 for(let j=0;j<4;j++)for(const f of [U,B,K,Z,D,X])y.push(x[f(j)])
 return y.concat(x[0],x[1])
}
function check(rows,stop,packets,tag){
 ok(['a60','a69','xv32O3'].includes(tag))
 ok(Array.isArray(packets)&&rows.length>0&&rows.length===packets.length*4)
 ok(nat(stop)&&stop>=rows.at(-1)[3]&&stop<=rows.at(-1)[4])
 const h=crypto.createHash('sha256'),buf=Buffer.alloc(26*8)
 let carry=[0,0,0],worst=Infinity,index=-1,total=0,low=0,high=0
 for(const [k,p] of packets.entries()){
    ok(Array.isArray(p)&&p.length===2)
    const [a,b]=device.audit('P/'+tag,...p)
    low+=a;high+=b;total+=p[0]
    const q=rows.slice(4*k,4*k+4)
    const an=Array(26).fill(0)
    for(let j=0;j<4;j++){
      const r=q[j]
      r.slice(8).forEach(device.value)
      an[2+j]=1000*r[1];an[18+j]=1000*(rows[4*k+j+1]?.[2]??stop)
    }
    an[0]=carry[2];an[2]=Math.max(carry[0],an[2]);an[18]=Math.max(carry[1],an[18])
    solve(q,p,null,0)
    const ticks=solve(q,p,an,1)
    for(let j=0;j<4;j++){
      const v=Math.max(ticks[6*j+5],j===3?ticks[25]:0),margin=q[j][5]*1000-v
      ok(nat(margin))
      if(margin<worst){index=4*k+j;worst=margin}
    }
    ticks.forEach((z,i)=>buf.writeBigInt64LE(BigInt(z),i*8));h.update(buf)
    carry=[ticks[19],ticks[23],ticks[25]]
 }
 return {packets:packets.length,intervals:41*packets.length,witness:h.digest('hex'),tightest_ps:worst,
    position:index,joined_ns:total,envelope_bounds_ns:[low,high]}
}
module.exports={check,root}
