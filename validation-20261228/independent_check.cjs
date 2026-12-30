'use strict';
// Independent exact counts, including all early and late paths. No driver use.
const A=require('node:assert/strict'),fs=require('node:fs'),P=require('node:path');
const G=require('node:zlib').gunzipSync,H=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const F=576,N=192,L=338,E=129,D=1n<<576n,S=1n<<288n,T=102n*D;
const triples=(e,l)=>[e,l,e+l].map(String);
function absorb(first,last){
   let v=[1n],a=0n;
   for(let i=1;i<=F;i++){
      v.push(0n);
      for(let j=i;j>0;j--)v[j]+=v[j-1];
      if(i===N){
         a=v.slice(first).reduce((x,y)=>x+y,0n)<<(BigInt(F-N));
         v.fill(0n,first)
      }
   }
   return triples(a,v.slice(last).reduce((x,y)=>x+y,0n))
}
function attack(forced){
   // State is a two-bit suffix. On odd indices, use only the previous label
   // for the disturbance. Independently propagate counts for both designs.
   let state=Array.from({length:4},()=>[0n]);state[0][0]=1n;let e=0n;
   for(let i=0;i<F;i++){
      const out=Array.from({length:4},()=>Array(i+2).fill(0n));
      for(let k=0;k<4;k++){
         const last=k&1,prior=k>>1;
         for(let c=0;c<2;c++){
            if(forced&&i%2&&c===last)continue;
            const wins=[30500000,30490000,30480000].map(anchor=>{
               const time=(j,prev,who)=>(anchor+(j%2?(prev?1000000:-1000000):0))*(who?102244:100000);
               const ref=i%32?time(i-1,prior,last):anchor*100000;
               const obs=time(i,last,c);
               return Number(c?obs<ref:obs>=ref)
            });
            A.equal(wins[0],wins[1]);A.equal(wins[1],wins[2]);
            const dest=out[2*last+c];
            for(let j=0;j<=i;j++)dest[j+wins[0]]+=state[k][j]
         }
      }
      if(i+1===N)for(const row of out){
         e+=row.slice(E).reduce((a,b)=>a+b,0n)<<BigInt(forced?192:384);
         row.fill(0n,E)
      }
      state=out
   }
   const l=state.reduce((n,v)=>n+v.slice(L).reduce((a,b)=>a+b,0n),0n);
   return triples(e,l)
}
function source(dir){
   const get=k=>fs.readFileSync(P.join(dir,k)),r=get('catalog74.json');
   A.equal(H(r),'0bcd6e4c17a0ed5d344ccb013fa7eb390f82c5304d7eafdd3cd4b9a47ba89b31');
   const plan=JSON.parse(r).duration;A.equal(plan.parts.length,44);
   const buf=Buffer.alloc(plan.size);let offset=0;
   for(const [i,p] of plan.parts.entries()){
      A.equal(p.name,'duration'+String(i).padStart(2,'0')+'.json.gz');
      const msg=get(p.name);A.equal(H(msg),p.stored);
      const item=JSON.parse(G(msg)),bytes=Buffer.from(item.bytes,'base64');
      A.equal(item.sequence,i);A.equal(item.mode,'duration');A.equal(item.offset,offset);
      A.equal(bytes.length,p.length);A.equal(H(bytes),p.raw);
      offset+=bytes.copy(buf,offset)
   }
   A.equal(offset,buf.length);A.equal(H(buf),plan.capture);
   const data=G(buf);A.equal(H(data),plan.logical);
   const segment=JSON.parse(data).segment;
   A.equal(segment.end_ns-segment.start_ns,1800457028700);
   A.equal(segment.guards,true);A.equal(segment.errors,0);
   const x=segment.rows.map(r=>r[10]);A.equal(x.length,58944);
   A(x.every(y=>Number.isSafeInteger(y)&&y>0&&Number.isSafeInteger(y*105000)));
   A.equal(x.reduce((i,j)=>i+j),1799066084303);return x
}
function pgf(x,off,g,n=N){
   // Two ordinary arrays, no packing. Use the four pairwise comparisons
   // instead of forming the scaled thresholds in the timing program.
   const v=[Array(n+1).fill(0n),Array(n+1).fill(0n)];v[0][0]=1n;
   const factor=[100000+g,102244];
   for(let i=0;i<n;i++){
      const risks=[];
      for(const c of [0,1]){
         const m=x[off+i]*factor[c];
         risks.push([0,1].map(p=>{
            const r=i%32?x[off+i-1]*factor[p]:30480000*factor[0];
            return Number(c?r>m:r<=m)
         }))
      }
      const [[a,b],[c,d]]=risks;
      for(let j=i+1;j>=0;j--){
         const one=(j>=a?v[0][j-a]:0n)+(j>=b?v[1][j-b]:0n);
         const two=(j>=c?v[0][j-c]:0n)+(j>=d?v[1][j-d]:0n);
         v[0][j]=one;v[1][j]=two
      }
   }
   const counts=v[0].map((x,j)=>x+v[1][j]);
   A.equal(counts.reduce((a,b)=>a+b),1n<<BigInt(n));return counts
}
function paths(x,g){
   let early=0n,late=0n;
   for(let off=0;off+F<=x.length;off+=F){
      const [u,v,w]=[0,N,2*N].map(h=>pgf(x,off+h,g));
      early+=u.slice(E).reduce((a,b)=>a+b,0n)<<384n;
      for(let j=N-1;j>=0;j--)w[j]+=w[j+1];
      for(let a=0;a<E;a++)if(u[a]!==0n){
         let remaining=0n;
         for(let b=Math.max(0,L-a-N);b<=N;b++)remaining+=v[b]*w[Math.max(0,L-a-b)];
         late+=u[a]*remaining
      }
   }
   return [g,...triples(early,late)]
}
function verify(q,dir){
   A.equal(q.format,'independent-pairs-1');A.equal(q.gpu_runs,0);A.equal(q.qualified,null);
   A.deepEqual(q.caps,[108,1,100,2]);A.deepEqual(q.starts,[30500000,30490000,30480000]);
   A.deepEqual(q.scale,[102244,100000]);A.equal(q.period,32);
   A.deepEqual([q.first,q.last,q.clean,q.rule],[192,576,[125,334],[129,338]]);
   A.deepEqual(q.denominators,[D,S,T].map(String));
   const clean=absorb(125,334),relax=[absorb(124,334)[2],absorb(125,333)[2]];
   A.deepEqual(q.exact,{clean,relax,forced:attack(true),fresh:attack(false)});
   A(BigInt(clean[2])*10800n<D&&relax.every(t=>BigInt(t)*10800n>D));
   const rows=q.stress.paths;
   A.equal(q.stress.source,'328f6fe939cef4c3fce1adac4468399f8ab931471636492d1257acd2bba51b69');
   A.deepEqual([q.stress.trials,q.stress.excluded,q.stress.scale_ppm],[102,192,10]);
   A.deepEqual(rows.map(t=>t[0]),[0,2244,2300,2500,2750,3000,3500,5000]);
   A.deepEqual(rows[1].slice(1),q.exact.fresh.map(z=>String(102n*BigInt(z))));
   const x=dir?source(dir):null;
   for(const [g,e,l,t] of rows){
      A([e,l,t].every(z=>typeof z==='string'&&String(BigInt(z))===z));
      A(BigInt(e)>=0n&&BigInt(l)>=0n&&BigInt(e)+BigInt(l)===BigInt(t)&&BigInt(t)<=T);
      A.equal(BigInt(e)%(1n<<384n),0n);
      if(x)A.deepEqual(paths(x,g),[g,e,l,t])
   }
}
if(require.main===module){
 verify(JSON.parse(fs.readFileSync(P.join(__dirname,'independent_counts.json'))),process.argv[2]);
 console.log('Independent count check'+(process.argv[2]?' including eight hypothetical effects':'')+'. No GPU result.')
}
module.exports={verify,pgf,absorb,attack};
