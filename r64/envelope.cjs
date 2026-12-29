'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const read=f=>JSON.parse(fs.readFileSync(f,'utf8'));
const day=86400;
function tally(list,ticks,start,stop){
  for(const [i,group] of list.entries()){
    const cut=group.reports.at(-1)[2];
    let n=0;
    for(const [t,tag] of group.events){
      if(tag!=='accepted')continue;
      const k=Number(++n>cut);
      const l=Math.max(0,t-start-day),r=Math.min(stop-start-day+1,t-start);
      if(r>l){ticks[k][l]++;ticks[k][r]--}
    }
    assert(n>=cut);
  }
}
function fromLocal(dir){
 const list=read(path.join(dir,'series.json'));
 const start=list[0].reports[0][0],stop=list.at(-1).reports.at(-1)[0];
 const primary=list[11].reports[0][0]-start;
 const n=stop-start-day+1;
 assert(n>=1&&n<=10000000);
 const arr=[new Int32Array(n+1),new Int32Array(n+1)];
 tally(list,arr,start,stop);
 const map=new Map(),pairs={};
 let supported=0,tail=0;
 for(let i=0;i<n;i++){
    supported+=arr[0][i];tail+=arr[1][i];assert(supported>=0&&tail>=0);
    if(i===n-1)pairs.latest=[supported,tail];
    if(i===primary)pairs.primary=[supported,tail];
    const row=[supported,tail],key=row.join('/');
    if(!map.has(key))map.set(key,[...row,0]);
    map.get(key)[2]++;
 }
 assert.equal(supported+arr[0][n],0);assert.equal(tail+arr[1][n],0);
 return {span_seconds:stop-start,window_seconds:day,unit:String(1n<<53n),settled:false,pairs,
         histogram:[...map.values()].sort((a,b)=>a[0]-b[0]||a[1]-b[1])};
}
function check(x){
 assert.deepEqual(Object.keys(x).sort(),['histogram','pairs','settled','span_seconds','unit','window_seconds']);
 assert.equal(x.settled,false);assert.equal(x.window_seconds,day);assert.equal(x.unit,String(1n<<53n));
 const full=x.span_seconds;
 assert(Number.isSafeInteger(full)&&full>=day&&full<1e8);
 const keys=new Set();
 let hi=0,best=0,tail=0,count=0,credit=0,backed=0,prev=[-1,-1];
 const reached=v=>(BigInt(v)<<53n)>=400000000000000n*86400n;
 for(const row of x.histogram){
   assert(row.length===3 && row.every(z=>Number.isSafeInteger(z)&&z>=0&&z<1e8));
   const [a,b,m]=row;
   assert(m && (a>prev[0]||(a===prev[0]&&b>prev[1])));prev=row;
   count+=m;hi=Math.max(hi,a+b);best=Math.max(best,a);tail=Math.max(tail,b);
   if(reached(a+b))credit+=m;
   if(reached(a))backed+=m;
   keys.add(JSON.stringify([a,b]));
 }
 assert.equal(count,full-day+1);
 assert.deepEqual(Object.keys(x.pairs).sort(),['latest','primary']);
 for(const t of Object.values(x.pairs))assert(keys.has(JSON.stringify(t)));
 return {windows:count,peak:hi,peak_supported:best,max_tail:tail,count_met:credit,supported_met:backed};
}
module.exports={fromLocal,check};
if(require.main===module){
 const v=read(path.join(__dirname,'envelope.json')),h=read(path.join(__dirname,'day.json')).hours;
 if(process.argv.length>2)assert.deepEqual(v,fromLocal(process.argv[2]));
 const sum=f=>h.reduce((a,q)=>a+q[f],0);
 assert.deepEqual(v.pairs.primary,[sum('supported'),sum('accepted')-sum('supported')]);
 console.log(JSON.stringify(check(v)));
}
