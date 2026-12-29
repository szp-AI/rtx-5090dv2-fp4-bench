'use strict';
// Rebuild 32-bit columns and compare all ordered warp pairs directly.
const a=require('node:assert/strict'),fs=require('node:fs'),P=require('node:path'),Z=require('node:zlib'),H=require('node:crypto');
const old=require('./schedule_effect.cjs');
const read=k=>JSON.parse(fs.readFileSync(P.join(__dirname,k+'.json')));
const thresholds=[0,32,64,128,1024,10240,102400,512000],nwarps=8160;
const tags=['b2','t2','b4','t4'],timed=tags.concat('d2');
const modes={all:[],exclude_barrier_probes:['b2','b4'],no_markers:timed};
const flags=()=>({affected_batches:0,batches:0,blocks:0,entry:thresholds.map(()=>0),exit:thresholds.map(()=>0),
  flagged:0,same_sign:0,max_exit_ns:0,cycles_at_max:0});
const blank=()=>Object.fromEntries(tags.map(t=>[t,flags()]));
function reduceBatch(out,blocks){
 let bad=false;out.batches++;
 for(const block of blocks){
  out.blocks++;
  let item=false,agreed=true;
  a(Math.min(...block.map(x=>x[4]))===0);
  for(const w of block){
    a(w[0]<=w[1]&&w[1]<w[2]&&w[2]<=w[3]&&w[4]<=w[5]&&w[5]<w[6]&&w[6]<=w[7]);
    a(w.slice(0,4).every(x=>x%32===0));
  }
  for(let j of [2,0]){
    let diff=0,cyc=Infinity;
    for(const x of block)for(const y of block){
      const t=x[j]-y[j+1],c=x[j+4]-y[j+5];
      if(t>diff){diff=t;cyc=c}else if(t===diff)cyc=Math.min(cyc,c);
    }
    const bins=j?out.exit:out.entry;
    thresholds.forEach((x,k)=>{if(diff>x)bins[k]++});
    if(diff>32){
      if(j&&(diff>out.max_exit_ns||diff===out.max_exit_ns&&cyc>out.cycles_at_max)){
        out.max_exit_ns=diff;out.cycles_at_max=cyc;
      }
      item=true;bad=true;
      if(cyc<=0)agreed=false;
    }
  }
  if(item){
    out.flagged++;if(agreed)out.same_sign++;
  }
 }
 if(bad)out.affected_batches++;
}
function probe(q,out){
 const m=q.markers,w=q.warps,n=nwarps/w;
 a.equal(q.mode,q.tag.startsWith('b')?3:2);a.equal(w,Number(q.tag[1]));
 a.equal(m.split,0);a.equal(m.unresolved,0);
 const blob=Z.inflateSync(Buffer.from(m.data,'base64'));
 a.equal(n+nwarps*32,m.size);a.equal(blob.length,m.size);
 a.equal(H.createHash('sha256').update(blob).digest('hex'),m.sha);
 const units=Array(170).fill(0),blocks=[];
 let lo=Infinity,hi=0;
 for(let b=0;b<n;b++){
   const slot=blob[b];a(slot<170);units[slot]++;
   const block=[];
   for(let j=b*w;j<b*w+w;j++){
     const row=[];
     for(let k=0;k<8;k++){
       let val=0;
       for(let byte=3;byte>=0;byte--)val=val*256+blob[n+(4*k+byte)*nwarps+j];
       row.push(val);
     }
     lo=Math.min(lo,row[0]);hi=Math.max(hi,row[3]);block.push(row);
   }
   blocks.push(block);
 }
 a.equal(lo,0);a.equal(hi,m.span_ns);a(units.every(x=>x>0));
 reduceBatch(out,blocks);
 return units.some(x=>x!==n/170);
}
function reconstruct(release){
 const [log,verdict]=old.fromRelease(release);
 old.replay(read('schedule_effect'),log,verdict);
 const hist={layout:blank(),warm:blank(),scored:blank()};
 const placement=Object.fromEntries(timed.map(t=>[t,[0,0,0,0]]));
 for(const [i,r] of log.rows.entries()){
   const t=r.tag;
   a.equal(r.phase,i<12?'layout':i<24?'warm':'measure');
   let uneven;
   if(t==='d2'){
     const d=r.markers;a.equal(d.changed,0);a.deepEqual(d.entry,d.exit);
     const all=d.entry.flatMap(([n,k])=>Array(k).fill(n));
     a.equal(all.length,170);a.equal(all.reduce((s,x)=>s+x,0),4080);
     uneven=all.some(n=>n!==24);
   }else if(tags.includes(t))uneven=probe(r,hist[i<24?r.phase:'scored'][t]);
   else{a.equal(r.markers,null);continue}
   if(i>=24)placement[t][(uneven?2:0)+(r.wall_ns>127000000?1:0)]++;
 }
 const estimates={};
 for(const [name,skip] of Object.entries(modes)){
   const sample=log.rows.slice(24).filter(r=>!skip.includes(r.tag)),s={n:sample.length};
   for(const key of ['wall_ns','event_ns']){
     const best=new Map();
     for(const r of sample)best.set(r.index,Math.min(best.get(r.index)??Infinity,r[key]));
     a.equal(best.size,6);
     s[key]=[...best.values()].reduce((x,y)=>x+y,0);
   }
   estimates[name]=s;
 }
 return {schema:'marker-order-and-selection-1',capture:verdict.source,thresholds,hist,placement,estimates,wait_ns:null,duration:null};
}
function review(d){
 const ref=read('schedule_effect');
 a.equal(d.capture,ref.source);a.equal(d.wait_ns,null);a.equal(d.duration,null);
 a.deepEqual(d.thresholds,thresholds);
 for(const section of ['layout','warm','scored'])for(const tag of tags){
   const r=d.hist[section][tag],n=section==='scored'?48:1;
   a.equal(r.blocks,n*nwarps/Number(tag[1]));a.equal(r.batches,n);
   a(r.flagged>=Math.max(r.entry[1],r.exit[1])&&r.flagged<=r.entry[1]+r.exit[1]&&r.same_sign<=r.flagged);
   a(r.affected_batches<=r.batches&&r.flagged>=r.affected_batches&&r.flagged*n<=r.blocks*r.affected_batches);
   for(const row of [r.entry,r.exit]){a.equal(row.length,thresholds.length);row.forEach((x,i)=>a(Number.isSafeInteger(x)&&x>=0&&x<=(i?row[i-1]:r.blocks)))}
   a(r.max_exit_ns%32===0);
   r.exit.forEach((x,i)=>a.equal(x>0,r.max_exit_ns>thresholds[i]));
 }
 for(const t of timed){
   const [x,y,v,w]=d.placement[t];
   a.equal(x+y+v+w,48);a.equal(y+w,ref.groups[t].reduce((s,p)=>s+p[2],0));
 }
 for(const [k,skip] of Object.entries(modes)){
   const groups=Object.entries(ref.groups).filter(([t])=>!skip.includes(t)).map(([,v])=>v);
   const r=d.estimates[k];a.equal(r.n,groups.length*48);
   for(const [j,key] of [[4,'wall_ns'],[5,'event_ns']]){
     const sum=groups[0].map((_,i)=>Math.min(...groups.map(v=>v[i][j]))).reduce((x,y)=>x+y,0);
     a.equal(sum,r[key]);
   }
 }
}
if(require.main===module){
 if(process.argv[2]==='--fixtures'){
   const data=JSON.parse(fs.readFileSync(0));
   for(const v of data){const c=flags();reduceBatch(c,v.blocks);a.deepEqual(c,v.answer)}
   console.log('Warp timing examples',data.length);
 }else{
   const d=read('marker_order');review(d);
   if(process.argv[2])a.deepEqual(reconstruct(process.argv[2]),d);
   console.log('R75 joint classification',d.hist.scored.b2.flagged+d.hist.scored.b4.flagged);
 }
}
module.exports={reconstruct,review};
