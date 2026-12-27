'use strict';
// Replay all endpoint loads in 32 ns ticks. No Python code or native modules.
const fs=require('node:fs'),zlib=require('node:zlib'),path=require('node:path'),assert=require('node:assert/strict');
function read(name){
 const b=fs.readFileSync(path.join(__dirname,name));
 return JSON.parse(name.endsWith('.gz')?zlib.gunzipSync(b):b);
}
const ix=read('../r46/matrices/index.json'),metadata=read('../r38/DV2-Frontier/partition01.json.gz').runs;
const saved=read('tails.json.gz'),n=170;
function grid(i){
 const a=[];
 for(let p of ix[i].parts){
   assert.match(p,/^(observed-\d\d-\d|controls-\d\d)\.json\.gz$/);
   const [q]=read('../r46/matrices/'+p).filter(x=>x.run===i);
   assert.equal(q.first,a.length);
   for(let group of q.data)a.push(group.map(v=>{
     let t=0;return v.map(x=>t+=x);
   }));
 }
 const r=Array(170);
 a.forEach((row,j)=>r[(53*j)%170]=row);
 assert.equal(a.length,n);
 return r;
}
const min=v=>Math.min(...v),max=v=>Math.max(...v),sum=v=>v.reduce((a,b)=>a+b,0);
const sorted=v=>v.slice().sort((a,b)=>a-b);
function med(q){const s=sorted(q);return (s[q.length>>1]+s[(q.length-1)>>1])/2}
function describe(g){
 const start=g.map(v=>v[0]),end=g.map(v=>v.at(-1)),time=g.map(v=>v.at(-1)-v[0]);
 return {stat:{start:med(start),median:med(time),first4:med(time.slice(0,4)),last4:med(time.slice(4)),
   max_end:max(end),max_span:max(time),extent:max(end)-min(start),front_end:max(end.slice(0,4)),back_end:max(end.slice(4))},
   spread:[max(start)-min(start),max(end)-min(end),min(time.slice(4))-max(time.slice(0,4)),min(end.slice(4))-max(end.slice(0,4))].map(x=>x*32)};
}
function spread(rows){
 const v=j=>rows.map(r=>r[j]),measure=a=>[min(a),med(a)*2,max(a),a.filter(x=>x>0).length,a.filter(x=>x>400000).length];
 return {groups:rows.length,max_start:max(v(0)),max_end:max(v(1)),end_above:measure(v(1))[4],elapsed:measure(v(2)),terminal:measure(v(3))};
}
function score(v){
 const a=sorted(v),d=(a.length-1)*19,low=Math.floor(d/20),high=Math.ceil(d/20);
 return [sum(a)*64,(a[low]*(20-(d%20))+a[high]*(d%20))*64,a.filter(x=>x>12500).length,64*max(a)];
}
function pairs(g){
 let t=g.map(describe),metrics={};
 for(const k of Object.keys(t[0].stat)){
   let a=[[],[]];
   for(let i=0;i<n;i+=2){
     a[0].push(Math.abs(t[i].stat[k]-t[i+1].stat[k]));
     a[1].push(Math.abs(t[i].stat[k]-t[(i+n-1)%n].stat[k]));
   }
   metrics[k]=a;
 }
 const chosen=Number(sum(metrics.start[1])<sum(metrics.start[0]));
 assert.notEqual(sum(metrics.start[1]),sum(metrics.start[0]));
 if(chosen)for(let h of Object.values(metrics))h.reverse();
 return {metrics,chosen,gaps:t.map(x=>x.spread)};
}
function progress(grid,W){
 const first={},last={},observations=[],lo=[0n,0n],hi=[0n,0n],scale=BigInt(W)*1000000n;
 let minRatio=Infinity,faster=0,longest=0;
 for(let g of grid){
    const h=g.slice(0,4),late=g.slice(4),a=min(h.map(v=>v[128])),b=max(h.map(v=>v[128])),
          c=max(late.map(v=>v[128])),s=min(g.map(v=>v[0])),l=max(late.map(v=>v[0]));
    let before=0,end=0;
    for(let v of late){
       const u=v.filter(x=>x<=a).length-1,z=v.filter(x=>x<=b).length-1;
       first[u]=1+(first[u]||0);last[z]=1+(last[z]||0);
       before+=u;end+=z;
    }
    const num=BigInt(508-end)*BigInt(a-l),den=BigInt(4+before)*BigInt(c-b);
    if(num>den)faster++;
    minRatio=Math.min(minRatio,Number(1000000n*num/den));
    longest=Math.max(longest,c-s);
    for(let j=0;j<2;j++){
       const num=scale*BigInt(512+end+4*j),den=BigInt(1024*32*(b-s));
       if(!lo[j]||lo[j]>num/den)lo[j]=num/den;
       hi[j]+=num/(den*170n);
    }
 }
 for(let k=1;k<=128;k++){
    const steps=grid.map(seq=>(min(seq.slice(4).map(v=>v[k]))-max(seq.slice(0,4).map(v=>v[k])))*32);
    observations.push([min(steps),med(steps)*2,max(steps),steps.filter(x=>x>0).length]);
 }
 const hist=x=>Object.entries(x).map(([k,v])=>[Number(k),v]);
 return {first:hist(first),last:hist(last),ratio_floor_ppm:minRatio,groups_above_one:faster,
    strict_throughout:sum(observations.map(v=>v[3])),step_cut:[0,15,31,63,95,126,127].map(k=>observations[k]),
    trace:require('node:crypto').createHash('sha256').update(JSON.stringify(observations)).digest('hex'),
    model:{reference:Number(scale/BigInt(32*longest)),lower:[Number(lo[0]),Number(hi[0])],upper:[Number(lo[1]),Number(hi[1])]}};
}
let cache=new Map();
for(let [i,r] of metadata.entries()){
 if(r.phase==='small')continue;
 const g=grid(i),p=pairs(g);cache.set(i,p);
 const row={run:i,kind:r.kind,phase:r.phase,blocks:r.requested,chosen:p.chosen,spread:spread(p.gaps),pairs:{}};
 for(let [k,h] of Object.entries(p.metrics))row.pairs[k]=h.map(score);
 if(r.phase==='observed'&&r.requested>1)row.progress=progress(g,r.ops);
 assert.deepEqual(row,saved.runs[cache.size-1]);
}
assert.equal(cache.size,48);
for(let [kind,all] of Object.entries(saved.summary)){
 const rows=saved.runs.filter(r=>r.kind===kind&&r.progress).map(r=>r.progress);
 const hist=tag=>{
    let seen={};for(let h of rows)for(let [k,v] of h[tag])seen[k]=(seen[k]||0)+v;
    return Object.keys(seen).map(x=>[Number(x),seen[x]]);
 };
 assert.deepEqual(all.progress,{first:hist('first'),last:hist('last'),strict:sum(rows.map(r=>r.strict_throughout)),
    ratio_min:min(rows.map(r=>r.ratio_floor_ppm)),faster:sum(rows.map(r=>r.groups_above_one)),
    equal_peak:max(rows.map(r=>r.model.upper[0])),flexible_peak:max(rows.map(r=>r.model.upper[1])),
    possible:[0,1].map(j=>rows.filter(r=>r.model.upper[j]>r.model.reference).length)});
 for(let [name,section] of Object.entries(all)){
    if(name==='progress')continue;
    const expected=metadata.flatMap((r,i)=>{
       let [phase,g]=name.split('_');
       if(kind!==r.kind||r.phase==='small'||(phase==='observed')!==(r.phase==='observed'))return [];
       return g==='all'||(g==='one')===(r.requested===1)?[i]:[];
    });
    assert.deepEqual(section.runs,expected);
    let p=expected.map(i=>cache.get(i));
    assert.deepEqual(spread(p.flatMap(q=>q.gaps)),section.dispersion);
    for(let k of Object.keys(p[0].metrics)){
       const a=p.map(q=>q.metrics[k]);
       const pooled=[0,1].map(j=>sorted(a.flatMap(x=>x[j])));
       const w=a.map(q=>q.map(score)),diff=w.map(([x,y])=>x[2]-y[2]);
       const omit=diff.map((_,i)=>sum(diff.filter((_,j)=>i!==j)));
       let comps=[];
       for(let j=0;j<4;j++)comps.push([-1,0,1].map(d=>w.filter(([x,y])=>Math.sign(x[j]-y[j])===d).length));
       const ranks=[-1,1].map(d=>pooled[0].filter((x,i)=>Math.sign(x-pooled[1][i])===d).length);
       assert.deepEqual({values:pooled.map(score),n:pooled[0].length,comparisons:comps,ranks,omit_tail:[min(omit),max(omit)]},section.metrics[k]);
    }
 }
}
console.log('Matched 48 complete runs, 12 progress traces and 108 sets of tail diagnostics.');
