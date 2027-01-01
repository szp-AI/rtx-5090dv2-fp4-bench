'use strict';
// Check every projected pattern, lift it to full rotations, and compare all prefixes.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),a=require('node:assert/strict');
const raw=f=>fs.readFileSync(path.join(__dirname,f)),obj=f=>JSON.parse(raw(f));
const b=obj('tri_choices.json'),h=obj('tri_host.json'),hash=q=>crypto.createHash('sha256').update(q).digest('hex');
a.equal(h.device,false);a.equal(h.credited_operations,0);
a.equal(h.phase,hash(raw('tri_phase.py')));a.equal(h.code,hash(raw('tri_replay.py')));
a.equal(h.negative_states,68);a.equal(b.device,false);a.equal(b.credited_ops,0);
a.equal(b.compatible,816);a.equal(b.columns,1956);
a.deepEqual(b.groups,[13,13,10]);a.deepEqual(b.exact,[41,33,30]);
const q=[0,16,3,22,8,27,14,0,19,6,25,12];
function series(k){
 let r=q.slice();
 for(let j=0;j<k;j++)r.push(r.shift()+1);
 let base=r[0];
 return Array.from({length:360},(_,i)=>(r[i%12]+30-base+Math.floor(i/12))%30)
}
const tiling=t=>t.slice(0,120).map(x=>7*x%10);
const space=(m,t,s)=>{
 const last=new Map(),v=[];let gap=0;
 for(let i=0;i<720;i++){
    let u=i%s*m+t[i%360]%m;
    if(last.has(u))gap=Math.max(gap,(i-last.get(u))/s);
    last.set(u,i);
    if(i<360)v.push(last.size);
 }
 a.equal(last.size,m*s);
 return {first:v.indexOf(m*s)+1,v,gap}
};
function count(row,s){
 let full=0;
 for(let start=0;start<120;start++){
   let u=0;
   for(let i=0;i<6;i++)u|=1<<row[(start+s*i)%120];
   const hit=n=>n.toString(2).split('1').length-1;
   a.equal(hit(u),6);
   u|=((u<<1)&1023)|(u>>9);a(hit(u)>=9);if(u===1023)full++;
   u|=((u<<1)&1023)|(u>>9);a.equal(u,1023);
 }
 return full
}
function bound(row,group){
 let opts=[],first=0;
 for(let slot=0;slot<6;slot++){
   const jobs=Array.from({length:60},(_,k)=>k*6+slot).filter(i=>row[i%120]===group);
   a.equal(jobs.length,6);
   let pairs=[];
   for(let x of jobs)for(let y of jobs){
      if(x%12>=6||y%12<6)continue;
      if(Math.abs(y-x)>=162&&Math.abs(y-x)<=198){
         first=Math.max(first,1+Math.min(x,y));
         if(slot||x<120)pairs.push([x,y])
      }
   }
   a.equal(pairs.length,slot?3:1);opts.push(pairs)
 }
 let best=360,ways=0;
 function search(i,points){
    if(i<6){for(let pair of opts[i])search(i+1,points.concat(pair));return}
    let run=0,worst=0;
    const set=new Set(points);
    for(let j=0;j<720;j++){
       run=set.has(j%360)?0:run+1;worst=Math.max(worst,run+1)
    }
    if(worst<best){best=worst;ways=0}if(best===worst)ways++
 }
 search(0,[]);
 a.equal(best,41);a.equal(ways,1);return first;
}
let words=[],sources=[];
for(let advance=0;advance<12;advance++){
 const t=series(advance),r=tiling(t);
 a.deepEqual([1,6,12].map(s=>count(r,s)),[10,80,0]);
 for(const s of [1,9])words.push(r.map(x=>x*s%10).join(''));
 const exact=space(30,t,6),g=space(10,t,6);
 for(const m of [30,10]){
   const z=[1,6,12].map(s=>space(m,t,s).gap);a.deepEqual(z,m===30?b.exact:b.groups)
 }
 const lower_bound=Math.max(...Array.from({length:10},(_,i)=>bound(r,i)));
 a.equal(lower_bound,exact.first);
 const result={advance,offsets:t.slice(0,12),first:g.first,fixed_copy:exact.first,seen_64:g.v[63],lower_bound,rotation:hash(Buffer.from(t))};
 a.deepEqual(result,b.offset_choices[advance]);sources.push(result);
}
a.deepEqual(words.sort(),b.projections);a.equal(new Set(words).size,24);
a.equal(Math.min(...sources.map(x=>x.first)),72);a.equal(Math.max(...sources.map(x=>x.seen_64)),56);
for (let name of process.argv.slice(2))a.deepEqual(fs.readFileSync(name,'ascii').trim().split(/\r?\n/),words);
a.equal(h.policies.length,2);
for (let [i,k] of [10,8].entries()){
 let t=series(k),v=h.policies[i];
 a.equal(v.name,['front72','prefix64'][i]);a.equal(v.checked_words,4512153600);
 a.equal(v.checked_bytes,360*(983040+3*16711680));a.equal(v.omitted_words_rejected,24);
 a.equal(v.joint,360);a.equal(v.address_plans,180);a.equal(v.copies,54000);
 function dips(m){let base=space(m,series(0),6).v;return space(m,t,6).v.flatMap((x,j)=>x<base[j]?[j+1]:[])}
 a.deepEqual(b.selected[i],{name:v.name,advance:k,weaker:dips(10),weaker_copy:dips(30)});
}
console.log('Projections',words.length,'lift minima and all prefix comparisons verified.');
