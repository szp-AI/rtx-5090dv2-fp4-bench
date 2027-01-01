'use strict';
// Enumerate admissible neighborhoods, then walk them up to a complete circular arrangement.
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict');
const grab=name=>JSON.parse(fs.readFileSync(path.join(__dirname,name)));
const z=grab('burst_summary.json');
function sets(k,n){
 const c=z.offsets[k],out=new Map();
 for(let i=0;i<12*n;i++){
   let y=[];
   for(let j=i;j<i+6;j++)y.push((c[j%12]+Math.floor(j/12))%n);
   a.equal(new Set(y).size,6);
   let m=y.reduce((v,g)=>v|(1<<g),0);
   out.set(m,y)
 }
 return out
}
function pop(x){
 let n=0;while(x){x&=x-1;n++}return n
}
function checkLarge(key){
 const windows=sets(key,30),bits=[...windows.keys()],events=[...windows.values()],all=(1<<30)-1;
 const neighbor=Array.from({length:30},(_,j)=>bits.reduce((m,s)=>s&(1<<j)?m&~s:m,all));
 // Subtract the first entry from a 6-tuple. The windows are shift invariant.
 for(let s of bits)a(windows.has(((s<<1)&all)|(s>>>29)));
 const ids=row=>{
    const i=row.length-6,x=row[i];let key=0;
    for(let k=i+1;k<i+6;k++)key=30*key+(30+row[k]-x)%30;
    return key
 };
 const links=new Map();
 function local(row,mask){
    if(row.length===6){
       let v=neighbor[row[5]]&~mask;
       for(const s of bits)if(!(mask&s)){v&=s;if(v===0)return}
       const next=[];
       while(v){const b=v&-v;v-=b;next.push(31-Math.clz32(b))}
       if(next.length)links.set(ids(row),next);
       return
    }
    let choices=neighbor[row.at(-1)]&~mask;
    while(choices){
       let b=choices&-choices;choices-=b;row.push(31-Math.clz32(b));local(row,mask|b);row.pop()
    }
 }
 local([0],1);
 const threshold=z.rows.find(r=>r.key===key&&r.model==='corrected').low;
 let result={geometry:0,at_least:0,better:0,threshold,distinct_sets:windows.size};
 const place=Array(30);
 function score(row){
    if(row[1]>row[29])return;
    result.geometry++;
    for(let j=0;j<30;j++)place[row[j]]=1<<j;
    let low=13950;
    for(const s of events){
       let mask=0;
       for(let j of s)mask|=place[j];
       let v=13950;
       for(let i=0;i<7;i++){
         let hit=pop(mask);
         if(hit<[6,12,16,20,24,27,30][i])return;
         v-=(30-i)*(30-hit);
         mask|=((mask<<1)&all)|(mask>>>29)
       }
       if(v<threshold)return;
       if(v<low)low=v
    }
    result.at_least++;
    if(low>threshold)result.better++
 }
 function join(row,mask){
    const n=row.length;
    if(n===36){score(row);return}
    const options=links.get(ids(row));
    if(!options)return;
    for(let j of options){
        const k=(row[n-6]+j)%30;
        if(n>=30?k!==row[n-30]:(mask&(1<<k)))continue;
        row.push(k);join(row,mask|(1<<k));row.pop()
    }
 }
 for(let x of links.keys()){
   const row=Array(6).fill(0);
   for(let t=5;t>0;t--){row[t]=x%30;x=Math.floor(x/30)}
   join(row,row.reduce((u,k)=>u|(1<<k),0))
 }
 return result
}
function checkSmall(){
 const events=[...sets('three',10).values()],map=Array(10);
 let n=0;
 const result={geometry:0,at_least:0,better:0,threshold:13503,distinct_sets:events.length};
 // Independently scan all 9!/2 unoriented orders.
 function all(row,mask){
    if(mask===1023){
       if(row[1]>row[9])return;n++;
       for(let j=0;j<10;j++)map[row[j]]=1<<j;
       let perfect=true;
       for(let s of events){
          let v=0;for(let j of s)v|=map[j];
          let pair=v|((v<<1)&1023)|(v>>>9);
          if(pop(pair)<9)return;
          if(pair!==1023)perfect=false;
       }
       result.geometry++;result.at_least++;result.better+=+perfect;
       return
    }
    for(let k=1;k<10;k++)if(!(mask&(1<<k))){row.push(k);all(row,mask|(1<<k));row.pop()}
 }
 all([0],1);a.equal(n,181440);return result
}
const result={first180:checkLarge('first180'),tight31:checkLarge('tight31'),three:checkSmall()};
a.deepEqual(result,grab('burst_opt.json'));
console.log('Checked maxima for the specified label permutations',Object.values(result).map(v=>v.threshold));
