'use strict';
const A=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
const source=require('./schedule_effect.cjs');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const tags=['b2','b4','t2','t4'],cut=127000000;
const base='first_spread_hi last_spread_lo last_spread_hi shortest_inner widest_gap'.split(' ');
const more='level_sep excess_sep excess_lead tail_lo tail_hi wall_lo wall_hi event_lo event_hi'.split(' ');
const digest='820b8792484156726399c938911d33f6de54924b1c120462461ead4588cc90ad';
const interval=a=>[Math.min(...a),Math.max(...a)];
const group=(names,a)=>Object.fromEntries(names.map((k,i)=>[k,interval(a.map(t=>t[i]))]));
const sort=(x,y)=>x-y;
function single(row){
 const w=Number(row.tag[1]),q=48/w,n=8160/w,m=row.markers;
 A.equal(row.warps,w);A.equal(row.phase,'measure');A.equal(row.mode,row.tag[0]==='b'?3:2);
 A.equal(m.split,0);A.equal(m.unresolved,0);
 const src=z.inflateSync(Buffer.from(m.data,'base64'));
 A.equal(src.length,m.size);A.equal(m.size,n+32*8160);A.equal(sha(src),m.sha);
 const blocks=Array.from({length:n},()=>[Infinity,0,Infinity,0]);
 // Read only the four timer columns, in reverse warp order.
 for(let i=8159;i>=0;i--){
    const t=[];
    for(let j=0;j<4;j++){
       let y=0;
       for(let b=3;b>=0;b--)y=256*y+src[n+(4*j+b)*8160+i];
       A.equal(y%32,0);t.push(y)
    }
    A(t[0]<=t[1]&&t[1]<t[2]&&t[2]<=t[3]);
    const r=blocks[Math.floor(i/w)];
    for(let j=0;j<4;j++)r[j]=(j%2?Math.max:Math.min)(t[j],r[j])
 }
 const sm=Array.from({length:170},()=>[]);
 blocks.forEach((b,i)=>{A(src[i]<170);sm[src[i]].push(b)});
 const entries=[],spans=[],holes=[];
 for(const b of sm){
    A(b.length>0);
    const pairs=[];
    for(const x of b){
        A(x[2]>x[1]);spans.push(x[2]-x[1]);pairs.push([x[1],1],[x[2],-1])
    }
    pairs.sort(([x,i],[y,j])=>x-y||j-i);
    let active=0,last=pairs[0][0],uncovered=0;
    for(const [t,mod] of pairs){
       if(active===0)uncovered+=t-last;
       active+=mod;A(active>=0);last=t
    }
    A.equal(active,0);holes.push(uncovered);
    const byCol=j=>b.map(v=>v[j]).sort(sort);
    entries.push({n:b.length,left:byCol(0)[0],right:byCol(1)[0],
                  lo:byCol(2).at(-1),hi:byCol(3).at(-1),excess:byCol(1)[q]})
 }
 const min=(e,k)=>Math.min(...e.map(x=>x[k])),max=(e,k)=>Math.max(...e.map(x=>x[k]));
 A.equal(min(entries,'left'),0);A.equal(max(entries,'hi'),m.span_ns);
 const head=[max(entries,'right'),max(entries,'lo')-min(entries,'hi'),
             max(entries,'hi')-min(entries,'lo'),Math.min(...spans),Math.max(...holes)];
 A.equal(head[4],0);
 const over=entries.filter(x=>x.n>q),under=entries.filter(x=>x.n<=q),ordinary=under.filter(x=>x.n===q);
 A.equal(row.wall_ns>cut,over.length>0);A.equal(row.event_ns>cut,over.length>0);
 let all=null;
 if(over.length){
    let minDiff=Infinity,pairs=0;
    for(const x of entries)for(const y of entries)if(x.n>y.n){
       A(x.lo>y.hi);minDiff=Math.min(minDiff,x.lo-y.hi);pairs++
    }
    const lo=max(over,'lo')-max(under,'hi'),hi=max(over,'hi')-max(under,'lo');
    const ext=[minDiff,min(over,'lo')-max(under,'hi'),max(under,'lo')-max(over,'excess'),
               lo,hi,row.wall_ns-hi,row.wall_ns-lo,row.event_ns-hi,row.event_ns-lo];
    const same=ordinary.length?[ordinary.length,min(ordinary,'lo'),max(ordinary,'hi')]:[];
    all=[pairs,ext,same]
 }
 return [row.index,row.wall_ns,row.event_ns,head,all]
}
function rebuild(folder){
 const [doc,report]=source.fromRelease(folder);A.equal(report.source,digest);A(doc.complete);A.equal(doc.rows.length,600);
 const bands={},parts={},exceptions=[];
 for(const tag of tags){
    const batch=doc.rows.filter(r=>r.phase==='measure'&&r.tag===tag).map(single);
    parts[tag]=batch;
    A.equal(batch.length,48);for(let i=2;i<8;i++)A.equal(batch.filter(b=>b[0]===i).length,8);
    const both=batch.filter(y=>y[4]),balanced=batch.filter(y=>!y[4]);
    bands[tag]={balanced:balanced.length,uneven:both.length,pairs:both.reduce((n,x)=>n+x[4][0],0),
         base:group(base,balanced.map(x=>x[3])),mixed:group(base,both.map(x=>x[3])),bounds:group(more,both.map(x=>x[4][1]))};
    for(const [ip,,,head,[pairs,ex,normal]] of both)if(Math.max(ex[6],ex[8])>cut){
       const other=balanced.filter(x=>x[0]===ip).map(x=>x[1]);
       A(Math.min(ex[5],ex[7])>cut);
       exceptions.push({tag,count:other.length,ref:interval(other),normal,wall:ex.slice(5,7),event:ex.slice(7),tail:ex.slice(3,5)})
    }
 }
 return {format:'r75-endpoints-1',source:digest,bands,exceptions,sample_digest:sha(JSON.stringify(parts)),new_runs:0,qualified:null}
}
function verify(q){
 A.equal(q.format,'r75-endpoints-1');A.equal(q.source,digest);A.equal(q.new_runs,0);A.equal(q.qualified,null);
 A.deepEqual(Object.keys(q.bands).sort(),tags);
 const xs=Object.values(q.bands);
 A.equal(xs.reduce((s,x)=>s+x.pairs,0),164669);A.equal(xs.reduce((s,x)=>s+x.uneven,0),30);
 for(const x of xs){
   A.equal(x.balanced+x.uneven,48);A.deepEqual(Object.keys(x.bounds).sort(),more.slice().sort());
   for(const r of [x.base,x.mixed]){
      A.deepEqual(Object.keys(r).sort(),base.slice().sort());A(r.first_spread_hi[1]<=96);
      A(r.shortest_inner[0]>0);A.deepEqual(r.widest_gap,[0,0])
   }
   A(x.base.last_spread_hi[1]<813000);A(x.mixed.last_spread_lo[0]>10270000);
   const b=x.bounds;
   A(b.excess_sep[0]>=5345024&&b.level_sep[0]>=3457632&&b.excess_lead[0]>=10848160)
 }
 A.equal(q.exceptions.length,1);
 const r=q.exceptions[0];A.equal(r.tag,'t2');A.equal(r.count,6);
 A(r.normal[0]===166&&r.normal[1]>cut&&r.ref[1]<cut&&r.wall[0]>cut&&r.event[0]>cut)
}
if(require.main===module){
 const q=JSON.parse(fs.readFileSync(path.join(__dirname,'placement_tail.json')));
 verify(q);if(process.argv[2])A.deepEqual(rebuild(process.argv[2]),q);
 console.log('R75 endpoint checks complete. No new runs.')
}
module.exports={verify,single,rebuild};
