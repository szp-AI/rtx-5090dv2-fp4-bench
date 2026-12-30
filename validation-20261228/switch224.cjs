'use strict';
// Second reader: prefix tables per second, event order, separate order-statistic bounds.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),A=require('node:assert/strict');
const hr=3600,T=43200,unit=2n**53n;
const sum=items=>items.reduce((a,b)=>a+b,0);
function gcd(x,y){return y?gcd(y,x%y):x<0n?-x:x}
function ref(a,b){
 const n=a+b; A(Number.isSafeInteger(n)&&Math.min(a,b)>=0&&n<=20000);
 let c=1n,t=0n;
 for(let k=0;k<=n;k++){
    if(Math.abs(2*k-n)>=Math.abs(b-a))t+=c;
    c=c*BigInt(n-k)/BigInt(k+1);
 }
 const total=1n<<BigInt(n);
 return Number((t*1000000000n+total/2n)/total)
}
function select(x){
 A.equal(x.schema,'peakminer-numeric-1');
 // The decimal token for the work unit is checked before JSON parsing below.
 A.equal(x.unit,Number(unit));
 let prev=0;
 const q=x.parts.filter((p,i)=>{
   A(Number.isSafeInteger(p.first)&&prev<=p.first&&p.first<=p.last);prev=p.last;
   if(!p.jobs.length){
     A(i>0&&i+1<x.parts.length);A.deepEqual(p,{first:p.first,last:p.first,reports:[],jobs:[],outcomes:[],version:null});return false
   }
   const inside=(a,b)=>a<=b&&b<=p.last&&Number.isSafeInteger(b);
   let t=p.first;
   for(const u of p.jobs){A(inside(t,u));t=u}
   let j=0,ac=0,bad=0,last=p.first;
   const feed=()=>{const [u,k,l]=p.outcomes[j++];A(inside(last,u));last=u;
     A(['ok','invalid','closed','error','stale'].includes(k));
     if(k==='ok'){A(Number.isInteger(l)&&l>=0&&u>=p.jobs[0]);ac++}if(k==='invalid')bad++};
   let r0=null;
   A.equal(Boolean(p.reports.length),Boolean(p.version));
   for(const row of p.reports){
     const [u,s,n,m]=row;A.equal(row.length,10);A(inside(p.first,u));A(s===null||Number.isInteger(s)&&s>=0&&s<50000);
     A(!r0||u>r0[0]&&u<=r0[0]+70);
     while(j<p.outcomes.length&&(p.outcomes[j][0]<u||(p.outcomes[j][0]===u&&(ac<n||bad<m))))feed();
     A.equal(ac,n);A.equal(bad,m);r0=row;
   }
   while(j<p.outcomes.length)feed();
   return true;
 });
 const idx=q.map((v,i)=>i).filter(i=>i&&q[i].version==='2.24.0'&&q[i-1].version==='2.23.0'&&q[i-1].last===q[i].first);
 A.equal(idx.length,1);
 const current=q[idx[0]],v=current.first,past=q.filter(p=>p.first<=v-24*hr&&p.last>v-24*hr);
 A.equal(past.length,1);A.equal(past[0].version,'2.23.0');A(past[0].last>=v-13*hr&&past[0].last<v-12*hr);
 return [past[0],q[idx[0]-1],current];
}
function buildColumns(p){
 const rp=p.reports,begin=p.first,stop=Math.min(p.last,begin+36*hr),len=stop-begin+1;
 // Sessions used by this comparison need only their first half day after switch.
 const tables=Array.from({length:10},()=>new Float64Array(len));
 let ready=null,run=0,cursor=1;
 for(let i=1;i<len;++i){
    const t=i+begin;
    while(cursor<rp.length&&rp[cursor][0]<t)cursor++;
    const row=rp[cursor],valid=t>rp[0][0]&&row&&row[1]!==null;
    run=valid&&row[7]===13801?run+1:0;
    if(run===T&&ready===null)ready=t-T;
    for(let k of [0,1,4,5,6,7,8,9])tables[k][i]=tables[k][i-1]+(valid?(k===0?1:row[k]):0);
 }
 const exact=p.outcomes.filter(e=>e[1]==='ok').slice(0,rp.at(-1)[2]);
 for(const [u] of exact)if(u<=stop)tables[2][u-begin]++;
 for(let j=1;j<len;j++)tables[2][j]+=tables[2][j-1];
 const total=(k,a,b)=>tables[k][b-begin]-tables[k][a-begin];
 function clip(a,b){
   A(begin<=a&&a<b&&b<=stop);
   const inRange=t=>a<t&&t<=b;
   const rows=rp.filter(r=>r[1]!==null&&inRange(r[0])).map(v=>v.concat(Math.ceil((v[0]-a)/hr)-1));
   const counts={ok:0,stale:0,invalid:0,closed:0,error:0};
   for(const [t,v] of p.outcomes)if(inRange(t))counts[v]++;
   const meter=total(0,a,b),confirmed=total(2,a,b);
   A.equal(counts.ok,confirmed);
   const summary={seconds:b-a,confirmed,accepted:counts.ok,unconfirmed:0,stale:counts.stale,invalid:counts.invalid,
    errors:counts.error+counts.closed,closed:counts.closed,session_gap_s:0,unpaired_s:b-a-meter,meter_seconds:meter,
    area_tenths:total(1,a,b),n:rows.length,memory:[...new Set(rows.map(r=>r[7]))].sort((a,b)=>a-b),
    jobs:p.jobs.filter(inRange).length,sums:[4,5,6,7,8,9].map(k=>total(k,a,b))};
   return [summary,rows]
 }
 function sweep(){
   A(ready!==null);
   return [28800,39600].map(seconds=>{
     const values=[],counts=[];
     for(let i=ready+seconds;i<=ready+T;i++){values.push(total(1,i-seconds,i));counts.push(total(2,i-seconds,i))}
     const rng=xs=>[Math.min(...xs),Math.max(...xs)];
     return {seconds,windows:values.length,area:rng(values),accepted:rng(counts)}
   })
 }
 return {clip,ready,sweep}
}
function match(l,r,layer){
 const sets=new Map();
 for(const [i,v] of [l,r].entries())for(const row of v){
    const [t,h,ac,bad,temperature,fan,power,mem,core,mv,hour]=row;
    const id=[mem,power,core,temperature,fan,mv,hour].slice(0,[1,2,3,4,6,7][layer]).join('/');
    if(!sets.has(id))sets.set(id,[[],[]]);sets.get(id)[i].push(h);
 }
 let cells=0,used=0,lo=0,hi=0,num=0n,den=1n;
 for(const [a,b] of sets.values()){
    const n=Math.min(a.length,b.length);if(!n)continue;
    cells++;used+=n;
    // Count each observed value in a frequency table instead of sorting rows.
    for(const [sign,values] of [[-1,a],[1,b]]){
       const f=new Map();for(const u of values)f.set(u,(f.get(u)||0)+1);
       function cheapest(order){
          let s=0,k=n;
          for(const v of [...f.keys()].sort((a,b)=>order*(a-b))){const d=Math.min(k,f.get(v));s+=v*d;k-=d;if(!k)break}
          A.equal(k,0);return s;
       }
       lo+=sign*cheapest(sign);hi+=sign*cheapest(-sign);
       const t=BigInt(values.length);
       num=num*t+BigInt(sign*n*sum(values))*den;den*=t;
       const factor=gcd(num,den);num/=factor;den/=factor;
    }
 }
 if(!cells)return null;
 den*=BigInt(10*used);const f=gcd(num,den);
 return {cells,used,min_tenths:lo,max_tenths:hi,mean:[String(num/f),String(den/f)]}
}
function study(doc){
 const [p,q,r]=select(doc),[prev,near,latest]=[p,q,r].map(buildColumns);
 const center=r.first;
 function pair(source,a,b,t,enable){
   const [before,x]=source.clip(a,a+t),[after,y]=latest.clip(b,b+t);
   return {before,after,tail_ppb:ref(before.confirmed,after.confirmed),
        strata:enable?Array.from({length:6},(_,k)=>match(x,y,k)):null}
 }
 return {format:'matched-switch-1',work:String(unit),days_accepted:null,independent_pool:null,
   comparisons:[[near,8,8],[prev,24,8],[prev,24,11]].flatMap(([k,j,t])=>[0,1].map(s=>
       pair(k,center-(j-s)*hr,center+s*hr,(t-s)*hr,!s))),
   continuous:pair(prev,prev.ready,latest.ready,T,false),moving:[prev.sweep(),latest.sweep()]}
}
function parse(file){
 const text=z.gunzipSync(fs.readFileSync(file)).toString('utf8');
 A.equal((text.match(/"unit"\s*:\s*9007199254740992(?=\s*[,}])/g)||[]).length,1);
 return JSON.parse(text);
}
function check(q){
 A.equal(q.format,'matched-switch-1');A.equal(q.days_accepted,null);A.equal(q.independent_pool,null);A.equal(q.work,String(unit));
 A.equal(q.comparisons.length,6);
 for(const s of [...q.comparisons,q.continuous]){
   const a=s.before,b=s.after;
   A.equal(a.seconds,b.seconds);A.equal(s.tail_ppb,ref(a.confirmed,b.confirmed));
   for(const x of [a,b]){
      A.equal(x.unconfirmed+x.session_gap_s,0);A.equal(x.accepted,x.confirmed);
      A.equal(x.meter_seconds+x.unpaired_s,x.seconds);A.equal(x.sums[3],x.memory[0]*x.meter_seconds);
      A(BigInt(x.confirmed)*unit<400000000000000n*BigInt(x.seconds));
   }
   if(s.strata)for(const cell of s.strata.filter(Boolean)){
     const [n,d]=cell.mean.map(BigInt);A(d>0n);
     const t=10n*n*BigInt(cell.used);
     A(BigInt(cell.min_tenths)*d<=t&&BigInt(cell.max_tenths)*d>=t);
   }
 }
 for(const ranges of q.moving)for(const row of ranges){A.equal(row.windows+row.seconds,T+1);A(row.accepted[0]<=row.accepted[1]&&row.area[0]<=row.area[1])}
}
if(require.main===module){
 const q=JSON.parse(fs.readFileSync(path.join(__dirname,'switch224.json')));
 check(q);
 if(process.argv[2])A.deepEqual(study(parse(process.argv[2])),q);
 console.log('Verified count probabilities and limits'+(process.argv[2]?', all windows and independent frequency matching.':'.'))
}
module.exports={parse,study,match,check,ref};
