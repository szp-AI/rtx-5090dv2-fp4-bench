'use strict';
// Enumerate the output addresses at each end and OR masks for all 465 intervals.
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict'),crypto=require('node:crypto');
const root=fs.existsSync(path.join(__dirname,'burst_summary.json'))?__dirname:path.join(__dirname,'..','public');
const prior=JSON.parse(fs.readFileSync(path.join(root,'burst_summary.json')));
const r=JSON.parse(fs.readFileSync(path.join(__dirname,'reuse_audit.json')));
const digest=s=>crypto.createHash('sha256').update(s).digest('hex');
a.deepEqual(r.steps,[1,6,12]);a.equal(r.starts,360);a.equal(r.combinations,13950);
a.equal(r.external,'a6ba6b173dcec100178b37f294523ced18e3c0c9');a.equal(r.device,false);a.equal(r.credited_ops,0);
if(process.argv[2]){
 a.equal(Object.keys(r.sources).length,7);
 for(const [key,h] of Object.entries(r.sources)){
    a(/^r(119|120|123|124)\/[a-zA-Z0-9_.]+$/.test(key)&&!key.includes('..'));
    a.equal(digest(fs.readFileSync(path.join(process.argv[2],key))),h);
 }
}
const old={1:[0,25,20,3,28,23,15,10,5,18,13,8],3:[0,8,3,14,29,7,16,25,20,28,13,22],6:[0,3,6,9,12,15,13,16,19,22,25,28]};
const latest={...old,3:[0,16,3,22,8,27,14,0,19,6,25,12]};
a.deepEqual(r.phase,latest);
a.deepEqual(r.physical,[0,1,3,6,7,9,12,14,15,18,20,21,23,26,27,29,2,4,5,8,10,11,13,16,17,19,22,24,25,28]);
function seq(k,name,m){
 const plan=k==='R120'?old[m]:k==='R124'?latest[m]:prior.offsets[name];
 const code=Array.from({length:360},(_,i)=>{
    if(k==='R112')return i%30;
    let y=(Math.trunc(i/12)+plan[i%12])%30;
    if(k==='76f5553')return prior.lookup[name][y];
    if(k==='R124'&&m===1){
        for(let p=0;p<30;p++)if((p*7)%30===r.physical[y])return p;
        throw Error("mapping")
    }
    return y;
 });
 if(k!=='R112')for(let j=0;j<12;j++)a.equal(new Set(code.filter((x,i)=>i%12===j)).size,30);
 return code
}
const bit=(t,m,j,k)=>1<<((j+7*t+k*(30/m))%30);
function gap(t,m,s,copies){
 let seen=new Map(),end=0,first=0;
 for(let n=0;n<720;n++)for(let b=0;b<(copies?1:m);b++){
    const key=String(n%s)+' '+bit(t[n%360],m,0,b);
    if(seen.has(key))end=Math.max(end,(n-seen.get(key))/s);
    else first=n+1;
    seen.set(key,n)
 }
 const missed=(30*s-seen.size)*30;
 return [missed,missed?null:first,missed?null:end]
}
function events(t,m,s,start){
 let mask=Array(30).fill(0);
 for(let i=start;i<start+6*s;i+=s)for(let j=0;j<30;j++)
    for(let b=0;b<m;b++)mask[j]|=bit(t[i%360],m,j,b);
 let byLength=Array(30).fill(-1);
 for(let low=0;low<30;low++){
   let hit=0;
   for(let high=low;high<30;high++){
      hit|=mask[high];let count=0;
      for(let q=hit;q;q&=q-1)count++;
      const index=high-low;
      if(byLength[index]===-1)byLength[index]=count;
      else a.equal(byLength[index],count)
   }
 }
 return byLength
}
const all=(t,m,s)=>t.map((_,i)=>events(t,m,s,i));
function calc(m,t,base,s){
 let v=all(t,m,s),original=all(base,m,s);
 let weight=x=>x.reduce((u,b,j)=>u+b*(30-j),0);
 let scores=v.map(weight),ref=original.map(weight),worst=Math.min(...scores);
 let counts={};for(let x of scores)counts[x]=(counts[x]??0)+1;
 return {worst,first:scores.indexOf(worst),best:Math.max(...scores),below:scores.filter((e,i)=>e<ref[i]).length,
   total:scores.reduce((a,b)=>a+b,0),hist:Object.keys(counts).map(k=>[Number(k),counts[k]]),
   floor:v[0].map((_,k)=>Math.min(...v.map(x=>x[k]))),digest:digest(JSON.stringify(v))}
}
const done=new Set();
for(const item of r.cases){
 const {name,case:kind,m}=item;
 a.equal(m,{first180:1,tight31:1,three:3,six:6}[name]);
 a((name!=='tight31'&&['R112','R120','R124'].includes(kind))||kind==='76f5553');
 const t=seq(kind,name,m),base=seq('R120',name,m);
 done.add(kind+' '+name);
 a.equal(item.signature,digest(Buffer.from(t)));
 a.deepEqual(item.intervals,[false,true].flatMap(c=>r.steps.map(s=>gap(t,m,s,c))));
 a.deepEqual(item.series,r.steps.map(s=>calc(m,t,base,s)));
 const example=[];
 for(let i=0;i<36;i+=6)for(let j=0;j<=23;j++)if(bit(t[i],1,j,0)===(1<<28))example.push([i,j]);
 a.deepEqual(item.checks,m===1?example:null);
}
a.equal(done.size,13);a.equal(r.cases.length,13);
console.log('Verified',done.size*360*3*465,'intervals across all 30 groups, plus the slot witness.');
