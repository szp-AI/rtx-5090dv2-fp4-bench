'use strict';
// Independent count by prefix differences at every millisecond start.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const z=require('node:zlib'),crypto=require('node:crypto');
const OPS=70093866270720n;
function span(stamps,T,w){
 const n=Math.floor(T/1e6)-w+1;
 a(n>0&&n<=1900001&&Number.isSafeInteger(n));
 const v=new Int32Array(n+w+1);
 for(const t of stamps){
    a(Number.isSafeInteger(t)&&t>=0&&t<=n+w-1);
    v[t+1]++;
 }
 for(let j=1;j<v.length;j++)v[j]+=v[j-1];
 const h=new Map();let lo=Infinity,hi=-1,min=Infinity,max=-1,first,last,pass=0;
 const target=Number((3352n*BigInt(w)*1000000000n+OPS-1n)/OPS);
 for(let i=0;i<n;i++){
    const k=v[i+w]-v[i];h.set(k,1+(h.get(k)||0));pass+=Number(k>=target);
    if(k<min){min=k;first=i}if(k>max){max=k;last=i}
    lo=Math.min(lo,v[i+w]-v[i+1]);hi=Math.max(hi,v[i+w+1]-v[i]);
 }
 const hist=[...h].sort((x,y)=>x[0]-y[0]);
 const pct=p=>{let k=Math.ceil(n*p/100);for(const [t,f] of hist)if((k-=f)<=0)return t};
 return {width_ms:w,starts:n,minimum:min,maximum:max,min_start_ms:first,max_start_ms:last,
   percentiles_5_50_95:[5,50,95].map(pct),need:target,at_target:pass,conservative_any:[lo,hi],count_hist:hist};
}
function run(folder){
 const read=k=>fs.readFileSync(path.join(folder,k)),s=JSON.parse(read('ceilings.json')),x=s.calculated;
 const ms=[],events=[];let step=0,adj=0;
 for(const [i,q] of s.chunks.entries()){
    a.equal(q.name,'bands'+String(i).padStart(2,'0')+'.json.gz');
    const b=read(q.name);a.equal(crypto.createHash('sha256').update(b).digest('hex'),q.sha256);
    for(const [d,,offset,v] of JSON.parse(z.gunzipSync(b))){
       step+=d;const t=step+offset;
       if(ms.length){a(t>=ms.at(-1));adj=Math.max(adj,t-ms.at(-1))}
       ms.push(t);events.push(v);
    }
 }
 a.equal(ms.length,x.shots);a.equal(events.reduce((a,b)=>a+b,0),x.event_ns);
 const dt=x.elapsed_ns,rows=[1000,5000,30000,60000,300000,900000,1800000].filter(t=>t*1e6<=dt).map(w=>span(ms,dt,w));
 return {complete:ms.length,elapsed_ns:dt,signed_ms_offset_floor:true,maximum_adjacent_ms:adj,event_ns:x.event_ns,
   upper_median_event_ns:events.sort((a,b)=>a-b)[events.length>>1],rows};
}
if(require.main===module){
 const folder=process.argv[2]||__dirname,summary=run(folder);
 a.deepEqual(summary,JSON.parse(fs.readFileSync(path.join(folder,'steady.json'))));
 console.log('Checked completions',summary.complete,summary.rows.map(r=>[r.width_ms,r.minimum,r.maximum]));
}
module.exports={span,run};
