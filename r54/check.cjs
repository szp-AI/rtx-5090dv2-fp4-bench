'use strict';
// Independent, read-only PRL and timing replay. No hardware commands.
const fs=require('node:fs'),assert=require('node:assert/strict'),z=require('node:zlib'),path=require('node:path');
function read(name){let v=fs.readFileSync(path.join(__dirname,name));return JSON.parse(name.endsWith('.gz')?z.gunzipSync(v):v)}
const list=read('six_hours.json'),expected=read('analysis.json.gz');
const day=86400,bin=day/4,unit=1n<<53n;
const ceil=t=>Number((BigInt(t)*400000000000000n+unit-1n)/unit);
const rate=(n,t)=>Number(BigInt(n)*unit/BigInt(t));
assert.equal(list.seconds,bin);assert.equal(list.difficulty,2097152);
assert.deepEqual(list.columns,['accepted','stale','invalid','ERROR']);
assert.equal(list.rows.length,8);
const total=values=>values.reduce((a,b)=>a+b,0);
function count(i,k){return [0,1,2,3].map(j=>total(list.rows.slice(i,i+k).map(row=>row[j])))}
const days=[count(0,4),count(4,4),count(0,8)],covers=[0,1,2,3].map(k=>count(k,5));
const generous=Math.max(...covers.map(row=>row[0]+row[1]+row[2]));
assert.deepEqual({days,hash_s:days.map((r,i)=>rate(r[0],i===2?2*day:day)),need_day:ceil(day),need_48h:ceil(2*day),
  covers,bound:Math.max(...covers.map(r=>r[0])),inclusive:generous,inclusive_hash_s:rate(generous,day),
  excluded:generous<ceil(day)},expected.prl);
for(let t=0;t<=day;t++){
   const j=Math.min(3,Math.floor(t/bin));
   assert(j*bin<=t && t+day<=(j+5)*bin);
}
if(process.argv[2]){
 const frames=JSON.parse(fs.readFileSync(process.argv[2]));
 const origin=frames[0].reports[0][0],events=frames.flatMap(x=>x.events);
 const start=Array(2*day+1).fill(0);
 for(let i=0;i<8;i++){
   const a=origin+bin*i;
   const selected=events.filter(([t])=>t>a&&t<=a+bin);
   assert.deepEqual(list.rows[i],list.columns.map(tag=>selected.filter(v=>v[1]===tag).length));
   for(let [t,kind] of selected)if(kind==='accepted')start[t-origin]++;
 }
 for(let t=1;t<=day*2;t++)start[t]+=start[t-1];
 let maximum=0;
 for(let t=day;t<=day*2;t++)maximum=Math.max(maximum,start[t]-start[t-day]);
 assert(maximum<=expected.prl.bound);
 console.log('Verified eight local bins and 86401 endpoints. Maximum accepted:',maximum);
}
const plan=read('../r46/matrices/index.json'),source=read('../r38/DV2-Frontier/partition01.json.gz').runs;
const perms=[];
for(let p=0;p<256;p++){
 const w=[p>>6,p>>4&3,p>>2&3,p&3];
 if(new Set(w).size===4)perms.push(w);
}
function fit(v){
 const x=v.flat().sort((a,b)=>a-b),sizes=[0,0,0,0,0];
 for(let row of v)sizes[row.filter(e=>e>1000).length]++;
 const quantiles=[50,95,99].map(q=>{
   const d=(x.length-1)*q,lo=Math.floor(d/100),hi=Math.ceil(d/100);
   return 2*(x[lo]*(100-d%100)+x[hi]*(d%100));
 });
 return {n:x.length,hit:x.filter(t=>t<=1000).length,quantiles,group_misses:sizes};
}
function check(w){
 const errors={latest:[],paired:[],prior:[],oracle:[]};
 const timing=[0,0,0],impossible=[0,0],by_duration=Array.from({length:4},()=>[0,0,0]);
 for(let g of w){
   const all=Math.max(...g.slice(0,4).map(q=>q[3]));
   for(let k of Object.keys(errors))errors[k].push([]);
   for(let j=0;j<4;j++){
     const f=g[j],v=g[j+4],x=v[1]-v[0],y=v[2]-v[1];
     assert(f[1]<=v[1]);
     timing[f[3]<=v[1]?0:f[3]<v[2]?1:2]++;
     const apply=d=>Math.abs(Math.max(x/2,Math.min(x,(x+d)/2))-y);
     const actual=apply(f[3]-v[1]),best=Math.abs(y-Math.min(x,Math.max(x/2,y)));
     errors.latest.at(-1).push(apply(all-v[1]));
     errors.paired.at(-1).push(actual);
     errors.prior.at(-1).push(apply(f[1]+2*x-v[1]));
     errors.oracle.at(-1).push(best);
     impossible[0]+=Number(y-x>1000);impossible[1]+=Number(x/2-y>1000);
     const id=(x>=150000?2:0)+(y>=150000?1:0);
     by_duration[id][0]++;by_duration[id][1]+=Number(actual>1000);by_duration[id][2]+=Number(best>1000);
   }
 }
 let per_method={};
 for(let k in errors)per_method[k]=fit(errors[k]);
 return {per_method,timing,impossible,by_duration};
}
const entire=[];let countRuns=0;
for(let [i,r] of source.entries()){
 if(r.kind!=='fp4'||r.phase!=='observed'||r.requested===1)continue;
 const grid=[];
 for(let f of plan[i].parts){
   assert.match(f,/^observed-\d\d-\d\.json\.gz$/);
   const [a]=read('../r46/matrices/'+f);
   assert.equal(a.run,i);assert.equal(a.first,grid.length);
   for(let g of a.data)grid.push(g.map(q=>{
      const t=total(q.slice(0,126))*32;
      return [t,t+32*q[126],t+32*(q[126]+q[127]),t+32*(q[126]+q[127]+q[128])];
   }));
 }
 const ranking=perms.map(p=>{
   let hit=0;
   for(let g of grid)for(let j=0;j<4;j++){
     const v=g[j+4],x=v[1]-v[0],y=v[2]-v[1],delay=g[p[j]][3]-v[1];
     const spent=Math.max(0,Math.min(delay,x));
     hit+=Number(Math.abs(spent+(x-spent)/2-y)<=1000);
   }
   return [hit,p];
 }).sort((a,b)=>b[0]-a[0]);
 assert(ranking[0][0]>ranking[1][0]);
 const arranged=grid.map(g=>ranking[0][1].map(j=>g[j]).concat(g.slice(4)));
 const result={run:i,blocks:r.requested,ranking,checks:check(arranged)};
 assert.deepEqual(result,expected.runs[countRuns++]);entire.push(...arranged);
}
assert.equal(countRuns,6);assert.deepEqual(check(entire),expected.timing);
console.log('Matched 48-hour coverage, 144 pairings, timing quantiles, information availability and error bounds.');
