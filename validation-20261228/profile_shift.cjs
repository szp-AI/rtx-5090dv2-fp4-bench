'use strict';
// Independent multiset differences, version and power partitions and matched version triples.
const path=require('node:path'),fs=require('node:fs'),a=require('node:assert/strict');
const read=(d,k)=>JSON.parse(fs.readFileSync(path.join(d,k)));
const dir=fs.existsSync(path.join(__dirname,'scaling.cjs'))?__dirname:path.join(__dirname,'../public');
const s=require(path.join(dir,'scaling.cjs')),labels=['dv2','std'];
function compare(x,y){
 const values=['version','limit','core','core_offset','mem','mem_offset','mV','watts','speed','marked_verified'];
 let old=x.slice(),matched=0;
 for(const row of y){
    const j=old.findIndex(q=>values.every(k=>q[k]===row[k]));
    if(j<0)continue;
    old.splice(j,1);matched++;
 }
 return [matched,old.length,y.length-matched]
}
const asc=(x,y)=>x-y;
function summary(v){
 if(!v.length)return {n:0};
 const scores=v.map(x=>x.speed*10).sort(asc);
 const marked=v.filter(x=>x.marked_verified).map(x=>x.speed*10);
 const n=scores.length;
 return {n,lo:scores[0],hi:scores.at(-1),mid20:scores[(n-1)>>1]+scores[n>>1],
    ge400:scores.filter(x=>x>=4000).length,verified:marked.length,
    verified_ge400:marked.filter(x=>x>=4000).length,verified_hi:marked.length?Math.max(...marked):null,
    pl400:v.filter(x=>x.limit===400).length};
}
function cohort(t){
 const all=new Map;
 for(const r of t){
   if(!r.core||!r.mem)continue;
   const key=JSON.stringify([r.limit,r.core,r.mem,r.core_offset,r.mem_offset,r.mV]);
   if(!all.has(key))all.set(key,[[],[],[]]);
   const v=/^2\.(22|23|24)\./.exec(r.version);
   if(v)all.get(key)[+v[1]-22].push(r)
 }
 let out=[];
 for(const entry of all.values()){
   if(!entry.every(v=>v.length===1)||entry[2][0].version!=='2.24.0')continue;
   out.push([entry[0][0].limit,entry.map(([r])=>[r.version,r.watts,r.speed*10,+r.marked_verified])])
 }
 return out.sort((x,y)=>x[0]-y[0]||JSON.stringify(x).localeCompare(JSON.stringify(y)))
}
function run(dirs){
 const report=read(__dirname,'profile_shift.json'),prev=read(dir,'scaling.json');
 a.equal(report.schema,'anonymous-profile-refresh-1');a.equal(report.local_acceptance,null);
 a.deepEqual(report.prior,prev.source.digest);
 s.verify(prev,dirs[0]);s.verify(report.updated,dirs[1]);
 const newest=report.updated.source;
 for(const key of labels){
   const v=report.details[key],c=newest.cards[key];
   for(let [slot,col]of [['all','all'],['limit','pl400']]){
       const [same,old,cur]=v[slot];
       a.equal(same+old,prev.source.cards[key][col].n);a.equal(same+cur,c[col].n);
   }
   a.equal(c.b224.pl400,v.rows224.length);
   a.deepEqual(summary(v.rows224.map(([watts,h,b])=>({watts,speed:h/10,marked_verified:!!b,limit:400}))),v.pl400_224);
   if(dirs.length===0)continue;
   a.equal(dirs.length,2);
   const [x,y]=dirs.map((f,i)=>{
     const raw=read(f,'market_'+key+'.json'),base=new URL('https://oc.peakminer.org/browse');
     base.searchParams.set('gpuModel',key==='dv2'?'RTX 5090 D V2':'RTX 5090');
     if(key==='std'){for(let k of ['wattMin','wattMax'])base.searchParams.set(k,400)}
     base.searchParams.set('version','any');a.equal(base.href,raw.source);
     a.equal(report.pages[i][key],raw.pages.length);
     let done=0;
     for(let v of raw.pages){
       if(done)base.searchParams.set('offset',done);
       a.equal(v.url,base.href);a(/^[a-f0-9]{64}$/.test(v.digest));
       a(Number.isInteger(v.count)&&v.count>0&&v.count<=50);done+=v.count
     }
     a.equal(done,raw.numeric.length);return raw.numeric;
   });
   const at=z=>z.filter(x=>x.limit===400),same=at(y),recent=same.filter(x=>x.version==='2.24.0');
   const abc=(x,y)=>x[0]-y[0]||x[1]-y[1]||x[2]-y[2];
   const near=x=>Math.abs(x.watts-400)<=2;
   a.deepEqual(v,{all:compare(x,y),limit:compare(at(x),same),pl400_224:summary(recent),
     pl400_223:summary(same.filter(x=>/^2\.23\./.test(x.version))),pl400_close:summary(same.filter(near)),
     close:summary(y.filter(near)),exact:summary(y.filter(x=>x.watts===400)),
     rows224:recent.map(r=>[r.watts,r.speed*10,+r.marked_verified]).sort(abc)});
   if(key==='dv2')a.deepEqual(report.common,cohort(y));
 }
 console.log('Rechecked new public cohorts',newest.cards.dv2.pl400.n,newest.cards.std.pl400.n,'all pairs',report.updated.result.all.limit.n);
}
if(require.main===module)run(process.argv.slice(2));
module.exports={run,compare,summary,cohort};
