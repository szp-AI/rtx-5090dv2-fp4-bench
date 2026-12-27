'use strict';
// Direct enumeration of the complete segments on either side of each cut.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),assert=require('node:assert/strict');
function read(f){
 const b=fs.readFileSync(path.join(__dirname,f));return JSON.parse(f.endsWith('.gz')?z.gunzipSync(b):b);
}
const index=read('../r46/matrices/index.json'),saved=read('effects.json.gz'),r=read('../r38/DV2-Frontier/partition01.json.gz').runs;
const min=q=>Math.min(...q),max=q=>Math.max(...q);
const twice=x=>{x.sort((a,b)=>a-b);return x[x.length>>1]+x[(x.length-1)>>1]};
const grid=i=>{
 let arr=[],offset=0;
 for(const file of index[i].parts){
   assert.match(file,/^(?:controls-\d\d|observed-\d\d-\d)\.json\.gz$/);
   const [a]=read('../r46/matrices/'+file).filter(z=>z.run===i);
   assert.equal(a.first,offset);
   for(const row of a.data){
     arr[(offset++*53)%170]=row.map(v=>{let p=0;return v.map(t=>p+=t*32)});
   }
 }
 assert.equal(offset,170);
 return arr;
};
function summarize(v){
 if(!v.length)return [0,null,null,0,0,0,0];
 return [v.length,twice(v.map(x=>x[0])),twice(v.map(x=>x[1])),...[0,64,320,5000].map(m=>v.filter(x=>x[0]>x[1]+m).length)];
}
function fixed(w){
 return [0,4].map(j=>{
    const pairs=w.flatMap(g=>g.slice(j,j+4).map(v=>[v[127]-v[126],v[128]-v[127]]));
    return [summarize(pairs),summarize(pairs.filter(v=>max(v)<150000))];
 });
}
function analyze(w){
 let trail=[],levels=[],positions=[],ties=[],all_flags=[];
 for(let k=120;k<=128;k++){
    let flags=[],points=[],loose=[],total=0,sides=[0,0,0,0];
    for(const g of w){
        const L=g.slice(0,4).map(v=>v[k]),F=g.slice(0,4).map(v=>v[128]);
        const a=min(L),b=max(L),late=g.slice(4);
        const wall1=a-max(late.map(x=>x[0])),wall2=max(late.map(x=>x[k]))-b;
        let first=0,remain=0;
        for(const t of late){
           let before=-1,post=-1,tie=-1;
           for(let j=1;j<=k;j++){
             if(t[j]<=a)before=j;
             if(t[j-1]>b&&post<0)post=j;
             if(t[j-1]>=b&&tie<0)tie=j;
           }
           first+=before+1;
           remain+=post<0?0:k-post+1;
           const pair=v=>v<1||before<1?null:[t[before]-t[before-1],t[v]-t[v-1]];
           points.push(pair(post));loose.push(pair(tie));
           if(before>0&&post>0){
              if(post===k)total++;
              const u=t[post-1],v=t[post];
              sides[v<min(F)?0:u<min(F)&&v>max(F)?1:u>max(F)?2:3]++;
           }
        }
        flags.push(remain*wall1>first*wall2);
    }
    levels.push(points);ties.push(loose);all_flags.push(flags);
    trail.push([k,flags.filter(Boolean).length,0,summarize(points.filter(Boolean)),total]);
    if(k>=126)positions.push(sides);
 }
 for(let j=0;j<9;j++)trail[j][2]=all_flags[j].filter((x,i)=>x&&all_flags[8][i]).length;
 const group=(s,strict,third)=>{
    const rows=[];
    for(let i=0;i<s[6].length;i++){
       const a=third?[s[6][i],s[7][i],s[8][i]]:[s[6][i],s[8][i]];
       if(a.every(Boolean)&&(!strict||a.every(z=>max(z)<150000)))rows.push(a);
    }
    let measures=rows[0].map((_,u)=>summarize(rows.map(t=>t[u])));
    if(third)return {steps:measures,falling:rows.filter(([x,y,z])=>x[1]>y[1]&&y[1]>z[1]).length};
    let transition=[0,0,0,0];
    for(let [a,b] of rows)transition[2*Number(a[0]-a[1]>64)+Number(b[0]-b[1]>64)]++;
    return [...measures,transition];
 };
 let comparisons=s=>({all:group(s,false,false),short:group(s,true,false)});
 return {trace:trail,matched:comparisons(levels),allow_tie:comparisons(ties),position:positions,
   triple:group(levels,false,true),short_triple:group(levels,true,true)};
}
function model(g){
 let rows=[];
 for(let i=0;i<170;i++)for(let j=4;j<8;j++){
    const v=g[i][j],x=v[126]-v[125],y=v[127]-v[126],z=v[128]-v[127];
    const estimates=[x,x*0.75];
    for(let step of [0,1,-1,53,-53]){
       const other=g[(i+step+170)%170];
       const t=max(other.slice(0,4).map(w=>w[128]))-other[j][126];
       const extra=Math.min(x,Math.max(t,0));
       estimates.push(extra+(x-extra)/2);
    }
    rows.push([max([x,y,z]),...estimates.map(u=>Math.abs(u-y))]);
 }
 return rows;
}
function fit(q){
 const run=v=>[v.length,Array.from({length:7},(_,i)=>{
    const errors=v.map(x=>x[i+1]);return [4*twice(errors),errors.filter(x=>x<=1000).length];
 })];
 return {all:run(q),short:run(q.filter(v=>v[0]<150000))};
}
function interval(g,i){
 let a=0,b=0;
 for(let v of g){a=Math.max(a,...v.slice(0,4).map(t=>t.at(-1)));b=Math.max(b,...v.slice(4).map(t=>t.at(-1)))}
 const wall=r[i].wall_ns,early=wall-b+a,total=174080;
 function rate(duration,remove=0){
    return Number((BigInt(r[i].ops)*BigInt(total-remove)*1000000n)/(BigInt(total)*BigInt(duration)));
 }
 const out={wall_ns:wall,ops:r[i].ops,first_end:a,last_end:b,suffix_ns:b-a,raw_ntops:rate(wall),
      erase_ntops:rate(early),extra_ppm:Math.floor((b-a)*1e6/early)};
 if(r[i].phase==='observed'){
   let missing=0,active=0;
   for(let v of g.flat()){
      if(v[128]>a)active++;
      for(let j=1;j<=128;j++)missing+=Number(v[j]>a);
   }
   Object.assign(out,{missing,strict_missing:missing-active,active,
      credited_ntops:[rate(early,missing),rate(early,missing-active)]});
 }
 return out;
}
let count=0;
for(const kind of ['int8','fp4']){
 let single=[],multi=[],fitted=[],tails=[];
 for(let [i,x] of r.entries()){
    if(x.kind!==kind||x.phase==='small'||(x.requested===1&&x.phase!=='observed'))continue;
    const w=grid(i),item={run:i,kind,phase:x.phase,blocks:x.requested};
    if(x.requested!==1){item.end=interval(w,i);tails.push(item.end)}
    if(x.phase==='observed'){
      item.same_step=fixed(w);
      if(x.requested===1)single.push(...w);
      else{
        multi.push(...w);item.cuts=analyze(w);
        if(kind==='fp4'){const t=model(w);item.transition=fit(t);fitted.push(...t)}
      }
    }
    assert.deepEqual(item,saved.runs[count++]);
 }
 const dense=tails.filter(x=>x.missing),suffix=tails.map(x=>x.suffix_ns);
 const totals={cuts:analyze(multi),single:fixed(single),multi:fixed(multi),suffix_ns:[min(suffix),max(suffix)],
      peak_actual:max(tails.map(x=>x.raw_ntops)),peak_erased:max(tails.map(x=>x.erase_ntops)),
      max_extra_ppm:max(tails.map(x=>x.extra_ppm)),missing:[min(dense.map(x=>x.missing)),max(dense.map(x=>x.missing))],
      dense_erased:max(dense.map(x=>x.erase_ntops)),dense_credited:[0,1].map(k=>max(dense.map(x=>x.credited_ntops[k])))};
 if(kind==='fp4')totals.transition=fit(fitted);
 assert.deepEqual(totals,saved.summary[kind]);
}
assert.equal(count,40);
console.log('Matched 40 runs, 9 cuts, shared samples, transition controls and work accounting.');
