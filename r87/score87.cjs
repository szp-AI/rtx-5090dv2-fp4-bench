'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),ok=require('node:assert/strict');
const file=fs.readFileSync(path.join(__dirname,'certificate87.json'));
const digest=crypto.createHash('sha256').update(file).digest('hex');
ok.equal(digest,'24f16b7d82889264902ee5c8d4c4d9527e6c9a32f5cee1185e8fe3137fb02df5');
const ref=JSON.parse(file),D=BigInt(ref.scale),n=48;
const range=n=>Array.from({length:n},(_,i)=>i);
const ix=range(n),tr=x=>range(x[0].length).map(c=>x.map(row=>row[c]));
function dot(a,b){
  ok.equal(a.length,b.length);
  let t=0n;
  for(let i=0;i<a.length;i++)t+=a[i]*b[i];
  return t;
}
const prod=(x,y)=>{const cols=tr(y);return x.map(a=>cols.map(b=>dot(a,b)))};
const ring=['q0','c8x64','m2l','m2h','m2e','m4l','m4h','m4e'];
const spec={min_ns:650000,need_inputs:5,drop:2,positive_lower_bound:true,shared_inputs:true,
   first_slot:2,targets:ring.slice(2),controls:ring.slice(0,2),times:['wall_ns','inside_ns','event_ns'],certificate:digest};
const seq=[0,2,3,4,5,7,1,6];
function make(layout){
   const rows=ix.map(i=>{const k=2+i%6,shift=Math.floor(i/6),q=j=>(layout[j]+shift)&7;
       return {row:shift,column:k,pair:8*q(k-2)+q(k-1),arm:q(k)};});
   const levels=[...new Set(rows.map(x=>x.pair))].sort((a,b)=>a-b);
   const flags=(x,list)=>list.map(u=>u===x?1n:0n);
   return rows.map(r=>[...flags(r.pair,levels),...flags(r.row,[1,2,3,4,5,6,7]),...flags(r.column,[3,4,5,6,7]),
        ...flags(r.arm,[1,2,3,4,5,6,7])]);
}
const full=make(seq),x=full.map(row=>ref.kept.map(i=>row[i])),b=ref.inverse.map(row=>row.map(BigInt));
const p=prod(x,b),gap=ix.map(i=>D-p[i][i]),w=[ix.map(()=>0n),...b.slice(-7)];
const pairs=[];
for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){
   const determinant=gap[i]*gap[j]-p[i][j]*p[i][j];
   ok(determinant>0n);
   pairs.push([i,j,determinant]);
}
function exact(){
   ok.deepEqual(ref.layout,seq);
   const old=make([0,1,7,2,6,3,5,4]);
   for(let i of ix)ok.deepEqual(old[i].slice(0,48).filter(v=>v),[1n]);
   ok.equal(new Set(old.map(row=>row.slice(0,48).indexOf(1n))).size,48);
   ok.equal(ref.kept.length,34);ok.equal(full[0].length,35);
   ok.deepEqual(prod(b,x),range(34).map(i=>range(34).map(j=>i===j?D:0n)));
   ok.deepEqual(p,tr(p));ok.deepEqual(prod(p,full),full.map(row=>row.map(v=>v*D)));
   ok.deepEqual(ref.hat,ix.map(i=>Number(p[i][i])));ok(gap.every(g=>g>0n&&g<D));
   ok.equal(pairs.length,1128);
   const det=pairs.reduce((s,t)=>s<t[2]?s:t[2],D*D);
   ok.equal(det*18696976n,D*D*540375n);
   const ratio=(s,v,den)=>{const [a,b]=s.split('/').map(BigInt);ok.equal(a*den,b*v);};
   let peak=0n,variance=0n,mass=0n,deleted=0;
   for(let i=0;i<8;i++)for(let j=0;j<i;j++){
      const v=ix.map(k=>w[i][k]-w[j][k]);
      const expect=[...range(28).map(()=>0n),...range(7).map(k=>D*BigInt(+(k+1===i)- +(k+1===j)))];
      ok.deepEqual(prod([v],full)[0],expect);
      const abs=v.map(a=>a<0n?-a:a),sum=abs.reduce((r,t)=>r+t),varSum=dot(v,v);
      if(varSum>variance)variance=varSum;if(sum>mass)mass=sum;
      for(let k of ix){
         if(abs[k]>peak)peak=abs[k];
         const reduced=ix.map(s=>v[s]*gap[k]+v[k]*(p[k][s]-(s===k?D:0n)));
         ok.equal(reduced[k],0n);ok.deepEqual(prod([reduced],full)[0],expect.map(a=>a*gap[k]));deleted++;
      }
   }
   ratio(ref.single,peak,D);ratio(ref.variance,variance,D*D);ratio(ref.absolute_sum,mass,D);
   ok.equal(deleted,1344);
   return {contrasts:28,direct_deletions:deleted,pair_deletions:pairs.length};
}
function estimate(times){
   ok(times.length===48&&times.every(t=>Number.isSafeInteger(t)&&t>0&&t<2000000000));
   const y=times.map(BigInt),beta=w.map(r=>dot(r,y)),error=ix.map(i=>D*y[i]-dot(p[i],y));
   const adjustment=pairs.map(([i,j,g])=>[i,j,g,error[i]*gap[j]+p[j][i]*error[j],error[j]*gap[i]+p[i][j]*error[i]]);
   const floor=(x,den)=>Number(x>=0n?x/den:-((-x+den-1n)/den));
   return (control,arm)=>{
      const diff=ix.map(i=>w[control][i]-w[arm][i]);
      const v=beta[control]-beta[arm],point=floor(v,D);
      const single=ix.map(i=>floor(v*gap[i]-diff[i]*error[i],D*gap[i]));
      const omit=adjustment.map(([i,j,g,l,r])=>floor(v*g-l*diff[i]-r*diff[j],D*g));
      return [point,Math.min(...single),Math.min(...omit),Math.max(...single),Math.max(...omit)];
   };
}
function block(group){
   ok.equal(group.length,64);
   const palette=range(8).map(i=>group[8*i].tag);
   ok.deepEqual([...palette].sort(),[...ring].sort());
   for(let i=0;i<64;i++){
      const r=group[i];ok.equal(r.slot,i);ok.equal(r.phase,'plain');ok.equal(r.index,group[0].index);
      ok.equal(r.tag,palette[((i>>3)+seq[i&7])&7]);
   }
   const inner=group.filter(r=>r.slot%8>1);
   const answer={};
   for(let k of spec.times){
      const term=estimate(inner.map(r=>r[k])),by={};
      for(let v of spec.targets)for(let b of spec.controls)by[v+'_'+b]=term(palette.indexOf(b),palette.indexOf(v));
      answer[k]=by;
   }
   return answer;
}
const passed=(b,v)=>spec.controls.every(c=>spec.times.every(t=>{
   const [a,x,y]=b[t][v+'_'+c];return a>=spec.min_ns&&x>0&&y>0;
}));
function check(rows){
   ok.equal(rows.length,384);
   const blocks=range(6).map(j=>{
      const group=rows.slice(64*j,64*j+64);ok.equal(group[0].index,j+3);return block(group);
   });
   const passing={},eligible=[];
   for(const v of spec.targets){
      passing[v]=range(6).filter(j=>passed(blocks[j],v)).map(j=>j+3);
      if(passing[v].length>=spec.need_inputs)eligible.push(v);
   }
   return {blocks,passing,eligible};
}
if(require.main===module)console.log('Verified',exact());
module.exports={spec,seq,exact,estimate,passed,check,block};
