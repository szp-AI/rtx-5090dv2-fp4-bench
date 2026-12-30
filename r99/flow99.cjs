'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),zip=require('node:zlib');
const ok=require('node:assert/strict'),eq=ok.deepStrictEqual;
const read=f=>fs.readFileSync(path.join(__dirname,f));
const file=f=>JSON.parse(read(f+'.json'));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const one=x=>x!==null&&typeof x==='object'&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x;
const encode=v=>JSON.stringify(v,(k,x)=>one(x));
const seq=n=>Array.from({length:n},(_,i)=>i);
const add=v=>v.reduce((a,b)=>a+b,0);
function hist(xs){
 let h=new Map();
 for(let key of xs)h.set(key,(h.get(key)||0)+1);
 return [...h.entries()].sort((a,b)=>a[0]-b[0]);
}
function loop(q,core){
 const [r,c,s,,n]=q.case,f=r*c,num=f*s,length=n/num,limit=q.registers,lp=q.loop;
 ok([4,8,16,32].includes(num)&&[64,128,256].includes(n));
 eq(65536/(s*length)*n*(32640/f),2139095040);
 ok([q.stores,q.loads,q.stack,q.local].every(k=>k===0));
 eq([lp.mma,lp.count,lp.end-lp.start+16],[n,core.length,16*core.length]);
 const ops=core.filter(t=>t.length===7);
 const u=core.filter(t=>t.length===1).flat();
 eq(u.filter(v=>v!==0),[1,2,3]);eq(u.length,lp.pads+3);
 eq(core.at(-1),[3]);eq(ops.length,n);
 const hex=v=>'0x'+v.toString(16);
 const control=['@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ','UIADD3 UR4, UPT, UPT, UR4, '+hex(length)+', URZ',
    'UISETP.NE.U32.AND UP0, UPT, UR4, '+hex(65536/s)+', UPT','BRA.U UP0, '+hex(lp.start)];
 const text=core.map(row=>{
   ok([1,3,7].includes(row.length)&&row.every(x=>Number.isSafeInteger(x)&&x>=0));
   if(row.length===1)return control[row[0]];
   const flags=row.at(-1);
   ok((flags&1)===0&&flags<(1<<(row.length-1)));
   const vals=row.slice(0,-1).map((x,i)=>{
      ok(x<limit);return 'R'+x+((flags>>i)&1?'.reuse':'');
   }).join(', ');
   return row.length===3?'MOV '+vals:'OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '+vals+', URZ, 0x0';
 });
 eq(sha(JSON.stringify(text)),q.body);
 eq([...new Set(ops.map(x=>x[0]))].sort((a,b)=>a-b),lp.destinations);
 const init=seq(limit).map(j=>({root:j,done:0})),values=init.slice(),counts=new Map();
 const distinct=new Map(),edges=new Map(),meta=new Map(),scale=new Set(),banks=new Map();
 const series=[],mats=new Set(),written=new Set(),A=new Set(),B=new Set();
 for(let lap of [0,1]){
   for(let [offset,row] of core.entries()){
     if(row.length===1)continue;
     if(row.length===3){values[row[0]]=values[row[1]];written.add(row[0]);continue}
     const [d,a,b,acc,h,sf]=row;
     ok([d,a,b,acc].every(v=>v%4===0&&v+4<=limit));ok(h+1<limit);
     ok(values[h+1]===values[sf]&&!values[sf].done&&!values[h].done);scale.add(values[sf].root);
     if(meta.has(a))eq(meta.get(a),values[h].root);else meta.set(a,values[h].root);
     A.add(a);B.add(b);
     const e=values[acc].root;
     const count=counts.get(e)||0;
     if(!count){ok(lap===0);edges.set(e,[a,b]);distinct.set(e,[])}
     eq(edges.get(e),[a,b]);
     for(let j of seq(4)){
        const z=values[acc+j];eq([z.root,z.done],[e+j,count]);
        mats.add(a+j);mats.add(b+j);written.add(d+j);
     }
     if(!lap){distinct.get(e).push([series.length,offset]);series.push([a,b])}
     counts.set(e,count+1);
     for(let j of seq(4))values[d+j]={root:e+j,done:count+1};
   }
   eq(counts.size,num);
   for(const [e,k] of counts){
     eq(k,(lap+1)*length);
     for(let j of seq(4))eq(values[e+j],{root:e+j,done:k});
   }
 }
 eq([A.size,B.size,meta.size,scale.size,mats.size],[r,c,r,1,4*(r+c)]);
 ok([...mats].every(x=>!written.has(x)));
 for(let [e,[a,b]] of edges){
   const id=a*256+b;
   if(!banks.has(id))banks.set(id,[]);
   banks.get(id).push(e);
 }
 eq(banks.size,f);ok([...banks.values()].every(l=>l.length===s));
 const all=[...meta.values(),...scale,...mats,...[...counts.keys()].flatMap(k=>seq(4).map(v=>v+k))];
 eq(all.length,new Set(all).size);
 const gaps=[],span=[];
 for(const list of distinct.values()){
    let prev=[list.at(-1)[0]-n,list.at(-1)[1]-core.length];
    for(let pos of list){gaps.push(pos[0]-prev[0]);span.push(pos[1]-prev[1]);prev=pos}
 }
 eq(add(gaps),n*num);eq(add(span),num*core.length);
 const pairs=series.map((v,j)=>v.map((a,k)=>a===series[(j+n-1)%n][k]));
 const features={parts:s,fragments:f,chains:num,gaps:hist(gaps),shortest:Math.min(...gaps),longest:Math.max(...gaps),
    span:[Math.min(...span),Math.max(...span)],reuse:[0,1].map(k=>pairs.filter(x=>x[k]).length),
    both:pairs.filter(x=>x[0]&&x[1]).length,hints:[1,2,3,4,5].map(k=>add(ops.map(x=>(x[6]>>k)&1))),
    merged:q.fadds,loop_mma:n,loop_other:core.length-n,moves:core.filter(x=>x.length===3).length,
    renamed:ops.filter(x=>x[0]!==x[3]).length,short:q.static_mma-n};
 return {features,banks,values,counts,limit};
}
function reverse(q,x){
 // Walk backwards from every distinct 32-bit store. Split a demand
 // only at an addition. Ordinary register clobbers must be dead here.
 const {features,banks,values,counts,limit}=loop(q,x[0]),live=new Map();
 let stores=0,adds=0;
 function use(reg,sink){ok(reg<limit&&!live.has(reg));live.set(reg,sink)}
 for(let j=x[1].length-1;j>=0;j--){
    const t=x[1][j];
    if(t.length===0)continue;
    const [op,d,a,b]=t;
    ok(t.every(x=>Number.isSafeInteger(x)&&x>=0)&&d<limit);
    eq(t.length,[3,3,4,2][op]);
    if(op===3){use(d,stores++);continue}
    if(op===0){ok([1,2].includes(a)&&d+a<=limit);for(let k=0;k<a;k++)ok(!live.has(d+k));continue}
    const sink=live.get(d);live.delete(d);
    if(op===1){ok(a<limit);if(sink!==undefined)use(a,sink);continue}
    eq(op,2);ok(sink!==undefined);use(a,sink);use(b,sink);adds++;
 }
 const want=[],found=seq(stores).map(()=>[]);
 for(const ids of banks.values()){
    for(let lane=0;lane<4;lane++)want.push(ids.map(x=>x+lane).sort((a,b)=>a-b).join('/'));
 }
 for(let [address,index] of live){
    const {root,done}=values[address];
    ok(done>0&&done===counts.values().next().value);found[index].push(root);
 }
 eq(found.map(v=>v.sort((a,b)=>a-b).join('/')).sort(),want.sort());
 eq(adds,q.fadds);eq(stores,4*features.fragments);eq(adds+stores,4*features.chains);
 return features;
}
function readset(tag){
 return [file(tag+'99'),JSON.parse(zip.gunzipSync(read(tag+'-flow99.json.gz')))];
}
module.exports={sha,read,file,encode,hist,readset,reverse,seq,add};
if(require.main===module){
 for(const name of ['base','tagged']){
   const [q,t]=readset(name);
   const results=q.map((row,i)=>reverse(row,t[i]));
   eq(sha(encode(results)),file('selection99')[name].all_features);
   console.log(name,'backward slices verified',results.length);
 }
}
