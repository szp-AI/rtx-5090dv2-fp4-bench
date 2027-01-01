'use strict';
// Window membership -> feasible transitions of 6-tuples -> oriented ring -> direct expansion of masks.
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict');
const top=fs.existsSync(path.join(__dirname,'burst_summary.json'))?__dirname:path.join(__dirname,'..','public');
const z=JSON.parse(fs.readFileSync(path.join(top,'burst_summary.json')));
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
 function masks(step){
    const out=new Set(),phase=z.offsets[key];
    for(let i=0;i<360;i++){
       let bits=0;
       for(let j=i;j<i+6*step;j+=step)bits|=1<<((phase[j%12]+Math.floor(j/12))%30);
       a.equal(pop(bits),6);out.add(bits)
    }
    return [...out]
 }
 const tail=masks(6),mark=masks(12);
 let result={geometry:0,admissible:0},counts={};
 const place=Array(30);
 function score(row){
    if(row[1]>row[29])return;
    result.geometry++;
    for(let j=0;j<30;j++)place[row[j]]=1<<j;
    for(const s of events){
       let mask=0;
       for(let j of s)mask|=place[j];
       for(let i=0;i<7;i++){
         let hit=pop(mask);
         if(hit<[6,12,16,20,24,27,30][i])return;
         mask|=((mask<<1)&all)|(mask>>>29)
       }
    }
    result.admissible++;
    function quick(w){
      let v=13950;
      for(const d of w){
        let bb=d,mask=0;
        while(bb){let b=bb&-bb;mask|=place[31-Math.clz32(b)];bb-=b}
        let cnt=0;
        for(let i=0;i<30;i++){
            let h=pop(mask);
            if(h===30){cnt+=(30-i)*(31-i)/2*30;break}
            cnt+=(30-i)*h;
            mask|=((mask<<1)&all)|(mask>>>29)
        }
        v=Math.min(cnt,v);
      }
      return v
    }
    const pair=[quick(tail),quick(mark)].join(' ');
    counts[pair]=(counts[pair]??0)+1;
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
 result.histogram=Object.entries(counts).map(([k,n])=>k.split(' ').map(Number).concat(n)).sort((x,y)=>x[0]-y[0]||x[1]-y[1]);
 return result
}

const result={first180:checkLarge('first180'),tight31:checkLarge('tight31')};
a.deepEqual(result,JSON.parse(fs.readFileSync(path.join(__dirname,'reuse_bounds.json'))));
console.log('Checked reuse minima by physical order',result.first180.histogram);
