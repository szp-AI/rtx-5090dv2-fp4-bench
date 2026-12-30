'use strict';
// Independent prefix-clock and relocation audit.
const fs=require('node:fs'),ok=require('node:assert/strict'),z=require('node:zlib'),crypto=require('node:crypto'),path=require('node:path');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r103'))?'..':'../release');
const read=k=>fs.readFileSync(path.join(root,k));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const unpack=b=>JSON.parse(z.gunzipSync(b)),sum=v=>v.reduce((a,b)=>a+b,0);
const parent='3b181551c89442ae626978392a3c231d878f7ca546f8771e0824d1c5dee49d05';
const old57='d3094041419684018e02147de3d9a2a49eee0812015cde9c0e9046ce6eb4c63e';
const archive='a08bd42d20b4420ac121307f65f6a2d072649026dfcda6d503ca56ffe114febd';
for(const [n,pin] of [[57,old57],[103,parent]]){
   const index=read('r'+n+'/SHA256SUMS');ok.equal(sha(index),pin);
   for(const line of index.toString().trim().split('\n')){
     const [digest,k]=line.split('  ');ok.equal(path.basename(k),k);ok.equal(sha(read('r'+n+'/'+k)),digest);
   }
}
const legacy=require(path.join(root,'r103/check103.cjs'));
function minimum(data){
   let a=-1,b=-1,n=0,time=0,total=0,core=0,zeros=0,start=0,finish=0,zeroTime=0;
   for(let [j,row] of data.entries()){
      const [step,,,t]=row;
      ok(Number.isSafeInteger(step)&&step>0&&Number.isSafeInteger(t)&&t>=0);
      if(t>0){
         if(a<0){a=j;start=time}
         else{core=time-start-data[a][0]}
         b=j;finish=time+step;total=n;zeros=zeroTime;
      }else if(a>=0){n++;zeroTime+=step}
      time+=step;
   }
   ok(a>=0&&b>=a);
   return {positive:[a,b],required_ns:core,outer_ns:finish-start,interior_zero_bins:total,interior_zero_ns:zeros};
}
function history(source){
 const q=JSON.parse(fs.readFileSync(path.join(__dirname,'history108.json')));
 ok.deepEqual([q.parent,q.r57,q.added_device_runs,q.existing_events.length],[archive,old57,0,12]);
 let original=null;
 if(source){
    const raw=fs.readFileSync(source);ok.equal(sha(raw),archive);
    original=unpack(raw).captures.count.rows;
 }
 let i=0;
 for(let tag of ['fp4','int8','h16','h32']){
   const d=unpack(read('r57/'+tag+'.json.gz'));
   ok.equal(d.count.length,3);
   for(let [rep,[steps,blocks]] of d.count.entries()){
      const {event_ns}=q.existing_events[i];
      if(original){
        const v=original.filter(z=>z.tag===tag&&z.rep===rep);
        ok.equal(v.length,1);ok.equal(Math.round(1e6*v[0].ms),event_ns);
        ok.deepEqual(v[0].pm.map(x=>[x[1]-x[0],x[2],x[3],x.at(-1)]),steps);
      }
      const bounds=minimum(steps),marker_ns=Math.max(...blocks.map(v=>32*sum(v)));
      ok.equal(sum(steps.map(x=>x[3])),356515840);ok.equal(blocks.length,170);
      ok(bounds.required_ns<=marker_ns&&marker_ns<=event_ns);
      ok.deepEqual(q.existing_events[i++],{algorithm:tag,repetition:rep,bounds,event_ns,marker_ns,
         event_margin_ns:event_ns-bounds.required_ns,marker_margin_ns:marker_ns-bounds.required_ns});
   }
 }
 return i;
}
function band(m,span){
 if(m<=span)return 'inside';
 return m<=Math.floor((span*1000+2000000)/999)?'edge':'conflict';
}
function order([lo,hi]){ok(lo<=hi);return lo>0?'late_less':hi<0?'early_less':'overlap'}
function relocation(grid,pair){
 const [u,v]=pair;
 const e=u.crossing_bins,l=v.crossing_bins;
 ok(e[0]<e[1]&&e[1]<l[0]&&l[0]<l[1]);
 const first=grid.findIndex(row=>row[3]>0),last=grid.findLastIndex(row=>row[3]>0);
 const t=grid.slice(first+1,last).flatMap((row,j)=>{
    if(row[3])return [];
    const k=j+first+1,a=k>e[0]&&k<e[1],b=k>l[0]&&k<l[1];
    return [[row[0],a?'early':b?'late':'other']];
 });
 const interval=[u.core[0]-v.cover[0],u.cover[0]-v.core[0]];
 const sign=order(interval);
 function move(to,sign){
   const gains=t.map(([x,y])=>x*(y===to?0:y==='other'?1:2)).sort((a,b)=>b-a);
   const shift=sum(gains);
   let best=order(interval)===sign?0:null;
   const current=[...interval];
   for(let [i,d] of gains.entries()){
       if(to==='early'){current[0]+=d;current[1]+=d}
       else{current[0]-=d;current[1]-=d}
       if(best===null&&order(current)===sign)best=i+1;
   }
   ok.equal(shift,Math.abs(current[0]-interval[0]));
   return [current,best];
 }
 const [left,toEarlyLess]=move('late','early_less'),[right,toLateLess]=move('early','late_less');
 return {crossings:[e,l],delta_ns:interval,direction:sign,all_late_ns:left,all_early_ns:right,robust:order(left)===order(right),
   min_moves_early_less:toEarlyLess,min_moves_late_less:toLateLess};
}
function assess(blob,prior,after,fixture=false){
 legacy.assess(blob,prior,fixture);
 const d=unpack(blob),checks=[],by_tag={};
 for(const [j,q] of d.profiles.entries()){
    const report=prior.series[j],row=d.rows[q.ordinal],b=minimum(q.grid),lo=b.required_ns;
    const event=band(lo,row.event_ns),wall=band(lo,row.wall_ns),marker=row.markers===null?null:band(lo,row.markers.span_ns);
    const bands=[event,wall,marker];
    const category=bands.includes('conflict')?'conflict':bands.includes('edge')?'edge':'inside';
    const usable=category==='inside',eligible=usable&&!!report.alignment?.allocation;
    const observed=usable?relocation(q.grid,[report.intervals[0],report.intervals.at(-1)]):null;
    const item={ordinal:q.ordinal,tag:q.tag,bounds:b,event,wall,marker,status:category,event_ns:row.event_ns,
       pm_usable:usable,marker_usable:eligible,observed,stable_sign:observed?.robust?observed.direction:null};
    checks.push(item);
    const v=by_tag[q.tag]??={total:0,event_totals_ns:[0,0,0],pm_slower_than_both:0,conflicts:0,edge:0,
        admitted:0,marker_admitted:0,positions_sensitive:0,withheld_or_sensitive:0,admitted_signs:{},robust_signs:{}};
    v.total++;
    const window=d.rows.slice(q.ordinal-1,q.ordinal+2).map(r=>r.event_ns);
    window.forEach((t,k)=>v.event_totals_ns[k]+=t);
    v.pm_slower_than_both+=Number(window[1]>Math.max(window[0],window[2]));
    if(category==='conflict')v.conflicts++;
    if(category==='edge')v.edge++;
    if(eligible)v.marker_admitted++;
    if(usable){
       v.admitted++;
       const s=observed.direction;v.admitted_signs[s]=(v.admitted_signs[s]??0)+1;
       if(observed.robust)v.robust_signs[s]=(v.robust_signs[s]??0)+1;
       else v.positions_sensitive++;
    }
    if(!observed?.robust)v.withheld_or_sensitive++;
 }
 const n=checks.filter(v=>v.pm_usable).length,robust=checks.filter(v=>v.stable_sign).length;
 const doc={parent,source:sha(blob),legacy_digest:prior.summary_hash,checks,preserved_events:d.rows.length,
    timing_usable:prior.timing_usable,by_tag,permitted_pm:n,robust,throughput:null,causality:false};
 ok.deepEqual(doc,after);
 return [doc.preserved_events,n,robust];
}
if(require.main===module){
 const [x,arg]=process.argv.slice(2);
 if(x==='--history')console.log('Historical controls',history(arg));
 else if(x==='--pipe'){
    const v=JSON.parse(fs.readFileSync(0));ok.equal(v.fixture,true);
    const b=Buffer.from(v.source,'base64');
    const totals=assess(b,v.legacy,v.revised,true);ok.deepEqual(totals,[296,90,88]);
    ok.throws(()=>legacy.assess(b,v.legacy));
    console.log('Synthetic events, admitted and invariant',totals);
 }else{
    ok.equal(x,'--verify');const v=JSON.parse(fs.readFileSync(0));
    console.log('Complete recording',assess(fs.readFileSync(arg),v.legacy,v.revised));
 }
}
module.exports={minimum,relocation,assess,history,band};
