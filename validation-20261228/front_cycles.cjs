'use strict';
// Decode transposed bytes, collect block ranks, then search for earliest contenders.
const a=require('node:assert/strict'),fs=require('node:fs'),p=require('node:path'),z=require('node:zlib');
const S=require('./schedule_effect.cjs'),sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const origin='820b8792484156726399c938911d33f6de54924b1c120462461ead4588cc90ad',tags=['t2','t4','b2','b4'];
const file=p.join(__dirname,'front_cycles.json.gz');
function unite(rows){
 a(rows.length>0);
 const target=rows[0].slice();
 for(const v of rows){a.equal(v.length,target.length);for(let i=0;i<v.length;i++)target[i]=(i%2?Math.max:Math.min)(target[i],v[i])}
 return target
}
const order=(a,b)=>a-b, seq=n=>Array.from({length:n},(_,j)=>j);
function sample(r){
 const w=Number(r.tag[1]),size=8160/w,m=r.markers;
 a.equal(w,r.warps);a.equal(r.phase,'measure');a.equal(r.mode,r.tag[0]==='t'?2:3);
 a(m.split===0&&m.unresolved===0);
 const src=z.inflateSync(Buffer.from(m.data,'base64'));
 a(src.length===m.size&&m.size===size+32*8160&&sha(src)===m.sha);
 const groups=seq(170).map(()=>[]),q=Buffer.allocUnsafe(32*8160);
 for(let j=0;j<32;j++)for(let i=0;i<8160;i++)q[32*i+j]=src[size+j*8160+i];
 let first=Infinity,finish=0,lo=Infinity;
 for(let k=0;k<size;k++){
   const v=[];
   for(let j=0;j<w;j++){
     const item=[];
     for(let h=0;h<8;h++)item.push(q.readUInt32LE(32*(w*k+j)+4*h));
     for(let b=0;b<4;b++)a.equal(item[b]%32,0);
     for(let f of [0,4])a(item[f]<=item[f+1]&&item[f+1]<item[f+2]&&item[f+2]<=item[f+3]);
     first=Math.min(first,item[2]);finish=Math.max(finish,item[3]);lo=Math.min(lo,item[0]);
     v.push(item)
   }
   a.equal(Math.min(...v.map(x=>x[4])),0);
   a(src[k]<170);groups[src[k]].push(v);
 }
 a.equal(lo,0);a.equal(finish,m.span_ns);
 const all=[],profiles=[];let normal=0,last=0,entry=0,following=Infinity;
 for(const ss of groups){
   const blocks=ss.slice().sort((a,b)=>Math.max(...a.map(t=>t[1]))-Math.max(...b.map(t=>t[1])));
   const starts=blocks.slice(0,12/w).flat(),next=blocks.slice(12/w).flat();
   a.equal(starts.length,12);a(next.length>0);
   entry=Math.max(entry,...starts.map(t=>t[1]));
   following=Math.min(following,...next.map(t=>t[0]));
   const warps=blocks.flat().sort((a,b)=>a[2]-b[2]);
   // A warp at index i can be first only if no other upper stamp is earlier.
   last=Math.max(last,Math.min(...warps.map(t=>t[3])));
   for(let i=0;i<warps.length;i++){
      const v=warps[i];
      if(warps.slice(0,i).some(row=>row[3]<v[2]))continue;
      if(v[1]>=first)throw Error('first exit after initial cohort');
      const a=v[2]-v[1],b=v[3]-v[0],l=v[6]-v[5],h=v[7]-v[4];
      all.push([a,b,l,h,Number(1000000n*BigInt(l)/BigInt(b)),Number((1000000n*BigInt(h)+BigInt(a-1))/BigInt(a))])
   }
   if(ss.length*w===48){
      normal++;
      if(r.tag==='t2'){
        const lower=ss.map(g=>Math.min(...g.map(t=>t[2]))).sort(order);
        const upper=ss.map(g=>Math.max(...g.map(t=>t[3]))).sort(order);
        profiles.push(lower.flatMap((t,j)=>[t,upper[j]]))
      }
   }
 }
 a(entry<first&&first<following);
 return {index:r.index,normal,wall:r.wall_ns,candidate:all.length,range:unite(all),
    entry,following,first,last,ranks:profiles.length===170||profiles.length===166?unite(profiles):[]}
}
function hinges(controls,y){
 const x=unite(controls),z=[y[10]-y[3],x[11]-x[2],y[47]-y[10],x[46]-x[11]];
 a(z.every(d=>d>0));
 const [a0,b,c,d]=z.map(BigInt),num=a0*d-b*c,den=2n*(a0+b+c+d);
 return [...z,Number(num>=0n?num/den:-((-num+den-1n)/den))]
}
function assess(g){
 for(const tag of tags){
   const group=g[tag];a.equal(group.length,48);
   for(let k=2;k<=7;k++)a.equal(group.filter(r=>r.index===k).length,8);
   for(const r of group){
     a(r.first>r.entry&&r.first<r.following&&r.candidate>=170);
     a.equal(r.normal!==170,r.wall>127000000);
     a.equal(r.ranks.length,tag==='t2'&&[166,170].includes(r.normal)?48:0);
     a.equal(r.range.length,6);
     for(let j=0;j<r.ranks.length;j++){
        a(r.ranks[j]>0&&(!j||j===1||r.ranks[j]>=r.ranks[j-2]));
        if(j%2)a(r.ranks[j]>=r.ranks[j-1])
     }
   }
 }
 const every=tags.flatMap(k=>g[k]);
 const extreme=every.reduce((x,y)=>x.first>y.first?x:y);
 a.equal(extreme.wall,139817500);a.equal(extreme.index,3);a.equal(extreme.normal,166);
 const rest=every.filter(r=>r!==extreme),other=g.t2.filter(r=>r!==extreme);
 const matched=other.filter(r=>r.index===3),balanced=matched.filter(r=>r.normal===170);
 const roll=x=>({range:unite(x.map(t=>t.range)),entry:Math.max(...x.map(t=>t.entry)),following:Math.min(...x.map(t=>t.following)),
        first:Math.min(...x.map(t=>t.first)),last:Math.max(...x.map(t=>t.last)),batches:x.length,candidates:x.reduce((s,t)=>s+t.candidate,0)});
 a(roll(rest).last<extreme.first);
 const slow=extreme.ranks,profiles=balanced.map(t=>t.ranks);
 const leave=[];
 for(let k=2;k<=7;k++){
   const x=g.t2.filter(t=>t.index===k&&t.normal===170);
   let n=0;
   for(const row of x){
     const [v,w,y,z]=hinges(x.filter(t=>t!==row).map(t=>t.ranks),row.ranks);
     if(BigInt(v)*BigInt(z)>BigInt(w)*BigInt(y))n++
   }
   leave.push([k,x.length,n])
 }
 return {example:roll([extreme]),matched:roll(matched),balanced:roll(balanced),other:roll(other),rest:roll(rest),early:roll(every),
         old:unite(profiles),slow,inequality:hinges(profiles,slow),leave}
}
function verify(data,folder){
 a(data.format==='r75-front-1'&&data.source===origin&&data.new_runs===0&&data.qualified===null);
 if(folder){
    const [doc,meta]=S.fromRelease(folder);
    a(doc.complete&&doc.rows.length===600&&meta.source===origin);
    for(const tag of tags){
       const list=doc.rows.filter(x=>x.phase==='measure'&&x.tag===tag).map(sample).sort((a,b)=>a.index-b.index||a.wall-b.wall);
       a.deepEqual(list,data.groups[tag]);
    }
 }
 const r=assess(data.groups);a.deepEqual(r,data.result);
 a.deepEqual(r.inequality,[23921888,23581440,78541760,78338464,53517]);
 a.equal(r.leave.reduce((s,row)=>s+row[2],0),3);
 a.deepEqual(r.slow.slice(-2),JSON.parse(fs.readFileSync(p.join(__dirname,'placement_tail.json'))).exceptions[0].normal.slice(1));
 return r
}
if(require.main===module){
 const r=verify(JSON.parse(z.gunzipSync(fs.readFileSync(file))),process.argv[2]);
 console.log('Rechecked early exits and clock increments.',r.example.candidates,r.other.candidates);
}
module.exports={sample,assess,verify,hinges};

