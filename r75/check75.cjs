'use strict';
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict'),z=require('node:zlib'),c=require('node:crypto');
const read=k=>fs.readFileSync(path.resolve(__dirname,k));
const sha=data=>c.createHash('sha256').update(data).digest('hex');
const fields=(d,a)=>ok.deepEqual(Object.keys(d).sort(),a.split(' ').sort());
const n=x=>Number.isSafeInteger(x)&&x>=0,eq=ok.deepEqual,W=8160;
const total=v=>{let r=v.reduce((a,b)=>a+b,0);ok(Number.isSafeInteger(r));return r};
function stats(v){
 if(!v.length)return [];
 const q=v.toSorted((a,b)=>a-b),m=q.length;
 return [m,q[0],q[m>>1]+q[(m-1)>>1],q[Math.ceil(m*.99)-1],q.at(-1),total(q)];
}
function replay(w,r,sync,event,wall){
 fields(r,'size sha unresolved split span_ns data');
 for(let k of ['size','unresolved','split','span_ns'])ok(n(r[k]));
 const num=W/w,bytes=num+32*W;
 ok((w===2||w===4)&&r.size===bytes&&r.split<=r.unresolved&&r.unresolved<=num);
 const b=Buffer.from(r.data,'base64');
 ok.equal(r.data,b.toString('base64'));ok(r.data.length<2*bytes);
 const bin=z.inflateSync(b,{maxOutputLength:bytes});
 ok.equal(bin.length,bytes);ok.equal(sha(bin),r.sha);
 function value(i,j){
    let a=num+4*j*W+i,v=0;
    for(let q=3;q>=0;q--)v=v*256+bin[a+W*q];
    return v;
 }
 const groups=[],per=new Map(),body=[],cycles=[];
 let first=Infinity,end=0,unresolved=0;
 for(let g=0;g<num;g++){
   const tag=bin[g],measured=tag!==255;
   const t=Array.from({length:w},(_,i)=>Array.from({length:8},(_,k)=>value(g*w+i,k)));
   groups.push({t,measured});
   if(!measured)unresolved++;
   for(const x of t){
      ok(x[0]<=x[1]&&x[1]<x[2]&&x[2]<=x[3]);
      first=Math.min(first,x[0]);end=Math.max(end,x[3]);
      if(measured){
        ok(x[4]<=x[5]&&x[5]<x[6]&&x[6]<=x[7]);
        body.push(x[2]-x[1]);cycles.push(x[6]-x[5]);
      }else ok(x.slice(4).every(y=>y===0));
   }
   if(measured){
      ok(tag<170&&tag<=per.size&&t.some(x=>x[4]===0));
      let row=per.get(tag)||{k:0,t:0};row.k++;
      row.t=Math.max(row.t,...t.map(x=>x[3]));per.set(tag,row);
   }
 }
 ok.equal(first,0);ok.equal(end,r.span_ns);ok(end>0&&end<=Math.min(event,wall)+200000);
 ok.equal(unresolved,r.unresolved);
 let placement=null;
 if(!unresolved&&per.size===170){
    const unit=[...per.values()],mean=48/w,most=Math.max(...unit.map(x=>x.k));
    const over=unit.filter(x=>x.k>mean),base=unit.filter(x=>x.k<=mean);
    const delay=end-Math.max(...base.map(x=>x.t));
    placement={extra:most-mean,above:over.length,tail_ns:delay,last_excess:delay>0,
       last_maximum:!unit.some(x=>x.t===end&&x.k!==most)};
 }
 function pair(col){
   let a=[],b=[],d=[],margin=[];
   for(let {t,measured} of groups){
      if(col>=4&&!measured)continue;
      const f=t.map(x=>x[col]),l=t.map(x=>x[col+1]);
      a.push(Math.max(...f)-Math.min(...f));b.push(Math.max(...l)-Math.min(...l));
      margin.push(Math.min(...l)-Math.max(...f));
      for(let i=0;i<w;i++)d.push(l[i]-f[i]);
   }
   return {sampled:stats(d),arrival:stats(a),release:stats(b),margin:stats(margin),negative:margin.filter(x=>x<0).length};
 }
 return {span_ns:end,eligible_blocks:num-unresolved,placement,sync,ns:[pair(0),pair(2)],cycles:[pair(4),pair(6)],
    body_ns:stats(body),body_cycles:stats(cycles)};
}
function generate(){
 const v=JSON.parse(fs.readFileSync(0));ok.equal(v.length,8);
 for(const [w,r,q] of v){
    const out=replay(w,r,q.sync,8000000,8100000);
    eq(out,q);
    for(const [k,a] of Object.entries({sha:'a'.repeat(64),size:5,span_ns:0,unresolved:12,split:4,data:r.data.slice(0,-4)}))
       ok.throws(()=>replay(w,{...r,[k]:a},q.sync,8000000,8100000));
 }
 console.log('Decoded and recomputed',v.length,'generated layouts');
}

const labels=['q0','b2','u4','t2','d2','s4','aa','u2','b4','p2','s2','t4'];
const clocks=['wall_ns','event_ns','with_checks_ns'];
const ops=280375465082880n;
function order(){
  const out=[];
  labels.forEach((t,i)=>out.push(['layout',0,-1,i,t]));
  labels.forEach((t,i)=>out.push(['warm',1,-1,i,t]));
  for(let period=0;period<4;period++){
     const all=new Set(),by=Array.from({length:12},()=>new Set());
     for(let z=0;z<12;z++){
       const side=z>=6?1:0,idx=(z+side+period)%6;
       let group=[0,1,-1,2,-2,3,-3,4,-4,5,-5,6].map(x=>labels[(12+2*idx+side+3*period+x)%12]);
       if(period%2)group.reverse();
       ok.equal((new Set(group)).size,12);
       group.forEach((t,j)=>{
         if(j>0)all.add(group[j-1]+t);
         by[j].add(t);
         out.push(['measure',2+idx,period,12*z+j,t]);
       });
     }
     ok.equal(all.size,132);ok(by.every(q=>q.size===12));
  }
  return out;
}
function control(v){
  const end=v.span_ns,loads=v.entry;
  fields(v,'span_ns changed entry exit groups');
  for(let pairs of [loads,v.exit]){
    eq(total(pairs.map(([x,y])=>x*y)),4080);
    ok(pairs.every(([x,y],k)=>n(x)&&n(y)&&x>0&&y>0&&(!k||pairs[k-1][0]<x)));
    ok(total(pairs.map(q=>q[1]))<=170);
  }
  if(v.changed||total(loads.map(q=>q[1]))!==170)return null;
  eq(v.entry,v.exit);eq(v.groups.map(q=>q.slice(0,2)),loads);
  const highest=Math.max(...loads.map(a=>a[0]));
  const last=Math.max(...v.groups.filter(a=>a[0]<=24).map(a=>a[4][2]));
  eq(end,Math.max(...v.groups.map(q=>q[4][2])));
  return {above:total(loads.filter(a=>a[0]>24).map(a=>a[1])),extra:highest-24,
    tail_ns:end-last,last_excess:last<end,last_maximum:v.groups.every(q=>q[0]===highest||q[4][2]<end)};
}
function sameFloat(x,y){
 if(typeof x==='number'&&!Number.isSafeInteger(x)){
    ok(Number.isFinite(y)&&Math.abs(x-y)<=1e-12*Math.max(1,Math.abs(x)));return;
 }
 if(typeof x==='object'&&x!==null){
    eq(Object.keys(x).sort(),Object.keys(y).sort());for(let k of Object.keys(x))sameFloat(x[k],y[k]);return;
 }
 eq(x,y);
}
function timing(rows,j){
 const by={};
 for(const t of labels){
   const filtered=rows.filter(r=>r.tag===t);
   eq(filtered.length,48);by[t]=filtered;
   ok.equal(j.scores[t].slow,filtered.filter(r=>r.wall_ns>127e6).length);
   for(const k of clocks){
     const ns=total(filtered.map(r=>r[k]));
     const m=(n,z,l)=>Array.from({length:n},(_,i)=>total(filtered.filter(r=>r[z]===i+l).map(r=>r[k])));
     sameFloat({ns,TOPS:Number(48n*ops)/(1000*ns),by_round:m(4,'side',0),by_input:m(6,'index',2)},j.scores[t][k]);
   }
 }
 const keys=['aa_q0','p2_q0','d2_p2','u2_p2','b2_d2','u4_q0'];
 for(let w of [2,4])for(let pair of ['su','tu','bt','bs'])keys.push(pair[0]+w+'_'+pair[1]+w);
 eq(Object.keys(j.contrasts).sort(),keys.sort());
 for(let pair of keys){
   const [a,b]=pair.split('_');
   for(let k of clocks){
     const d=by[a].map((r,i)=>r[k]-by[b][i][k]),x=j.scores[a][k],y=j.scores[b][k];
     function wins(z){return x[z].filter((v,i)=>v<y[z][i]).length}
     sameFloat({difference:stats(d),ratio:y.ns/x.ns,faster:d.filter(v=>v<0).length,
       rounds:wins('by_round'),inputs:wins('by_input')},j.contrasts[pair][k]);
   }
 }
}
function panels(trace){
 const ret={};
 for(let tag of ['d2','t2','b2','t4','b4']){
    const scored=trace.filter(x=>x.tag===tag&&x.row>=24);
    const known=scored.filter(x=>x.placement!==null),uneven=known.filter(x=>x.placement.extra>0);
    const z={count:scored.length,position_known:known.length,unbalanced:uneven.length,
       slow_known:known.filter(x=>x.slow).length,slow_unbalanced:uneven.filter(x=>x.slow).length,
       last_excess:uneven.filter(x=>x.placement.last_excess).length,last_maximum:uneven.filter(x=>x.placement.last_maximum).length,
       extra_tail_ns:stats(uneven.map(x=>x.placement.tail_ns))};
    if(tag!=='d2'){
       z.body_ns=total(scored.map(x=>x.body_ns.at(-1)??0));z.body_cycles=total(scored.map(x=>x.body_cycles.at(-1)??0));
       z.warps=total(scored.map(x=>x.body_ns[0]??0));
       for(let name of ['ns','cycles']){
           z[name]=[0,1].map(edge=>{
              const part=scored.map(x=>x[name][edge]).filter(x=>x.sampled.length),copy={negative:total(part.map(x=>x.negative))};
              for(let key of ['arrival','sampled','release','margin']){
                  const q=part.map(x=>x[key]);
                  copy[key]={n:total(q.map(x=>x[0])),total:total(q.map(x=>x[5])),maximum:q.length?Math.max(...q.map(x=>x[4])):null,p99_per_batch:stats(q.map(x=>x[3]))};
              }return copy;
           });
       }
    }
    ret[tag]=z;
 }
 return ret;
}

const nat=n;
function paired(d){
 const q=d.paired_queries, again=new Map(d.rechecks.map(r=>[r[0],r]));
 ok.equal(q.length,d.samples.length+again.size);
 let last=0,index=0,first=0,second=0,max=0,min=Infinity;
 function pair(j,lo,hi,badCount){
   const r=q[index++];
   ok(Array.isArray(r)&&r.length===10&&r.every(nat));
   const [i,mask,a,b,c,e,x,y,n,bad]=r;
   ok(i===j&&bad===badCount&&bad<=n&&n>=x&&n>=y&&n<=x+y);
   ok(lo<=a&&a<=b&&b<=c&&c<=e&&e<=hi&&e-a<250e6);
   ok(mask>0&&mask===(Number(x>0)|2*Number(y>0)));
   if(mask!==3)ok.equal(last,3);
   if(!x){ok(c-b>=90e6);second++}
   if(!y)first++;
   last=mask;max=Math.max(max,e-a);min=Math.min(min,n);
 }
 for(const [j,s] of d.samples.entries()){
   if(again.has(j)){
      const [,,number,a,b]=again.get(j);
      pair(j,a.census1_ns,a.power0_ns,number);
      pair(j,a.power1_ns+88e6,b.census0_ns,0);
   }else pair(j,s.start_ns,s.e0_ns,0);
 }
 ok.equal(index,q.length);
 return {polls:index,first_only:first,second_only:second,longest_ns:max,smallest_union:min};
}

function coverage(d,j){
 const root=fs.existsSync(path.join(__dirname,'../r64'))?'../r64':'../release/r64';
 const f=path.resolve(__dirname,root,'power_interval.cjs');
 eq(sha(fs.readFileSync(f)),'f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
 const {compare}=require(f);
 const m=d.samples,cp=d.checkpoints;
 eq([d.seen,d.after_release,d.final_check],[true,true,true]);
 eq(m[0].delta_mJ,0);ok(m[11].start_ns>=11900e6&&m.at(-1).sample_ns<d.end_ns&&d.end_ns<120e9);
 const all=m.slice(),base='W limit enforced C util clock flags',load='external compute new_mixed';
 function obs(x,i,extra){
   fields(x,base+' '+load+' '+(extra?'census0_ns census1_ns power0_ns power1_ns':'start_ns e0_ns e1_ns sample_ns delta_mJ retry_bad'));
   for(const [k,a] of Object.entries(x)){
     ok(Number.isFinite(a)&&a>=0);
     if(!['W','limit','enforced','compute','external'].includes(k))ok(nat(a));
   }
   ok(x.C<63&&x.W>0&&x.W<2000&&x.limit===400&&x.enforced===400&&x.util<=100&&!(x.flags&232));
   ok(x.external<35&&x.compute<.5&&x.compute<=x.external&&x.clock<1e5);
   if(i<12)ok(x.C<60&&x.W<170&&x.util<25);
 }
 const clients=[],retry=[];
 for(const [i,s] of m.entries()){
    obs(s,i,false);clients.push([i,0],[i,1]);
    if(i>0&&i<12)ok(s.start_ns-m[i-1].sample_ns>=990e6);
    if(i>=4)ok(m.slice(i-4,i+1).some(x=>x.external<15));
    if(s.retry_bad){clients.push([i,1],[i,0]);retry.push(i)}
 }
 ok.deepEqual(d.client_checks,clients);ok.deepEqual(d.rechecks.map(q=>q[0]),retry);
 for(const [j,delay,n,a,b] of d.rechecks){
    const x=m[j];ok(nat(delay)&&delay>=88e6&&delay<350e6&&n===x.retry_bad&&j>0);
    for(const v of [a,b]){
       obs(v,j,true);
       ok(v.census0_ns<=v.census1_ns&&v.census1_ns<=v.power0_ns&&v.power0_ns<=v.power1_ns);
    }
    ok(a.census0_ns===x.start_ns&&a.power1_ns+delay<=b.census0_ns&&b.census1_ns<=x.e0_ns&&
       x.e1_ns<=b.power0_ns&&b.power1_ns<=x.sample_ns);
    for(const k of base.split(' '))ok.equal(b[k],x[k]);
    for(const k of load.split(' '))ok.equal(x[k],Math.max(a[k],b[k]));
    all.push(a);
 }

 eq(paired(d),j.dual);eq(j.paired_censuses,clients.length/2);
 eq(cp.length,1215);let index=0,prior=-1,last=-1;
 for(const [i,[a,k]] of cp.entries()){
   ok(n(a)&&a>=prior);
   let force=i<13||i>=1213,due=force||a-last>=205e6;
   eq(k,due?index:-1);prior=a;
   if(due){
      eq(m[index].start_ns,a);
      prior=m[index].sample_ns;index++;last=a;
   }
   if(!force){
      const x=d.rows[Math.floor((i-13)/2)],after=(i-13)%2===1;
      ok(a>=(after?x.end_ns:x.include_start)&&prior<=(after?x.checked_ns:x.begin_ns));
   }
 }
 eq(index,m.length);eq(index,j.samples.samples);eq(Math.max(...all.map(t=>t.C)),j.samples.peak_temp);
 const gap=Math.max(...m.slice(13,-1).map((q,i)=>q.e1_ns-m[12+i].e0_ns));
 eq(gap,j.gap_ns);
 const start=d.rows[24].include_start,end=d.rows.at(-1).checked_ns;
 const e=compare(m,start,end);
 sameFloat(e,j.energy);
 eq(j.timing_eligible,e.consistent===true&&e.enough_coverage&&gap<=1e9);
 sameFloat(Number(576n*ops)/(1000*(end-start)),j.whole_TOPS);
}
function check(b,j){
 const d=JSON.parse(z.gunzipSync(b,{maxOutputLength:75*2**20}));
 eq(sha(b),j.source);ok.equal(d.complete,true);
 const q=JSON.parse(read('plan75.json')),images=JSON.parse(read('images75.json'));
 const ops1=order();eq(ops1,q.schedule);eq(ops1.length,600);
 eq(d.rows.length,600);eq(q.ops,Number(ops));eq(q.words,16711680);
 for(let file of ['plan75.json','images75.json'])eq(sha(read(file)),d.references[file]);
 for(let file of ['scheme75.py','build75.py','audit75.py','run75.py','record75.py','paired75.py'])eq(sha(read(file)),d.program[file]);
 for(let s of ['dynamic','paired']){
    eq(d.device_capacity[s],d.probe_capacity[s]['4']);
    for(let w of [2,4]){
       let cap=d.probe_capacity[s][w];
       ok(n(cap)&&cap>0&&cap*w<=48&&images.images[s].reg*cap*w*32<=65536);
    }
 }
 eq(d.uploads,d.final_inputs);
 const trace=[];
 let time=0,launches=0,scored=0;
 for(const [i,r] of d.rows.entries()){
    const t=r.tag;
    eq([r.phase,r.index,r.side,r.pos,t],ops1[i]);eq(r.errors,0);eq(r.words,q.words);
    const key=['q0','aa'].includes(t)?'q0':['p2','d2'].includes(t)?'dynamic':'paired';
    const w=key==='q0'?4:Number(t[1]),calls=key==='q0'?4:1;
    const mode=key==='paired'?'ustb'.indexOf(t[0]):t==='d2'?3:0;
    eq([r.warps,r.grid,r.launches,r.mode,r.count,r.boundaries],[w,8160/w/calls,calls,mode,4,true]);
    eq(q.arms[t],[key,calls,r.grid,w,mode]);launches+=calls;if(i>=24)scored+=calls;
    for(let v of [r.include_start,r.begin_ns,r.end_ns,r.checked_ns]){ok(n(v)&&v>time);time=v}
    eq(r.wall_ns,r.end_ns-r.begin_ns);eq(r.with_checks_ns,r.checked_ns-r.include_start);
    ok(n(r.event_ns)&&r.event_ns>0&&r.event_ns<1200e6&&r.wall_ns<1400e6&&999*r.event_ns<=1000*r.wall_ns+2000000);
    if(mode<2){eq(r.markers,null);continue}
    let u=key==='dynamic'?{span_ns:r.markers.span_ns,placement:control(r.markers)}:replay(w,r.markers,mode===3,r.event_ns,r.wall_ns);
    trace.push({row:i,tag:t,slow:r.wall_ns>127e6,...u});
 }
 eq([j.launches,j.timed_launches,j.batches,j.scored,j.words,j.duration],[launches,scored,600,576,600*q.words,null]);
 eq([launches,scored,trace.length],[900,864,250]);
 coverage(d,j);timing(d.rows.slice(24),j);eq(panels(trace),j.profiles);
 const norm=x=>Array.isArray(x)?x.map(norm):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,norm(x[k])])):x;
 eq(sha(JSON.stringify(norm(trace))),j.trace);
 console.log('Recomputed',trace.length,'traces and',j.launches,'launches. Timing eligibility',j.timing_eligible);
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(args[0]==='--pipe')generate();
 else if(args.length===2)check(fs.readFileSync(args[0]),JSON.parse(fs.readFileSync(args[1])));
 else if(args.length===0)check(require('./archive75.cjs').run(),JSON.parse(read('analysis75.json')));
 else throw Error('arguments');
}
module.exports={check,replay,control};
