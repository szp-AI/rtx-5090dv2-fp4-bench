'use strict';
const {reverse,readset,sha}=require('./flow99.cjs');
const ok=require('node:assert/strict'),fs=require('node:fs');
const edits=JSON.parse(fs.readFileSync(0,'utf8'));
ok.equal(edits.length,3168);
function bind(q,b){
 const [r,c,s,,n]=q.case;
 const hex=x=>'0x'+x.toString(16);
 const ctl=['@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ','UIADD3 UR4, UPT, UPT, UR4, '+hex(n/(r*c*s))+', URZ',
  'UISETP.NE.U32.AND UP0, UPT, UR4, '+hex(65536/s)+', UPT','BRA.U UP0, '+hex(q.loop.start)];
 return sha(JSON.stringify(b.map(row=>{
   if(row.length===1)return ctl[row[0]];
   const r=row.slice(0,-1).map((v,k)=>'R'+v+((row.at(-1)&(1<<k))?'.reuse':'')).join(', ');
   return row.length===3?'MOV '+r:'OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '+r+', URZ, 0x0';
 })));
}
for(let family of ['base','tagged']){
 const [R,T]=readset(family);
 const list=edits.filter(x=>x[0]===family);
 ok.equal(list.length,1584);
 for(let [,i,g,j,k,x] of list){
   ok([i,g,j,k].every(Number.isInteger)&&i>=0&&i<324&&[0,1].includes(g)&&j>=0&&j<T[i][g].length);
   const q=R[i],t=T[i],a=k<0?t[g]:t[g][j],key=k<0?j:k;
   ok(Object.hasOwn(a,key));
   const initial=a[key],prior=q.body;
   ok.notDeepStrictEqual(initial,x);
   try{
      a[key]=x;
      if(!g)q.body=bind(q,t[0]);
      ok.throws(()=>reverse(q,t),e=>e.code==='ERR_ASSERTION'&&typeof e.actual!=='string',String(i));
   }finally{a[key]=initial;q.body=prior}
 }
}
console.log('R99 altered traces rejected',edits.length);
