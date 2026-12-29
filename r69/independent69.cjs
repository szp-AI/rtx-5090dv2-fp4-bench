'use strict';
// Second implementation. Different order reconstruction and exact ratios.
// The disjoint groups survive. No processor labels, wall dates or addresses.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),a=require('node:assert/strict');
const sha=v=>require('node:crypto').createHash('sha256').update(v).digest('hex');
const read=k=>fs.readFileSync(path.join(__dirname,k)),data=k=>JSON.parse(read(k));
const names=['q0','d2','p4','grid','p1','d8','single','p2','loop','d4','p8','d1'];
const OPS=280375465082880n,columns=['wall_ns','event_ns','with_checks_ns'];
function sum(x){return x.reduce((u,v)=>u+v,0);}
function series(xs){
 if(!xs.length)return null;
 const v=xs.slice().sort((x,y)=>x-y),n=v.length;
 return [n,v[0],v[(n-1)>>1]+v[n>>1],v[n-1],sum(v)];
}
function tags(){
 const out=[];
 for(let i of [0,1])names.forEach((t,j)=>out.push([i?'warm':'layout',i,-1,j,t]));
 for(let i=0;i<3;i++)for(let k=0;k<12;k++){
   const id=([0,3,1,4,2,5][k%6]+2*i+(k>=6))%6;
   const start=(2*id+i*4+(k>=6))%12;
   for(let l=0;l<12;l++){
     const j=(start+(l%2?(l+1)/2:-l/2)+12)%12;
     out.push(['measure',id+2,i,12*k+l,names[j]]);
   }
 }
 const unique=new Set(out.slice(24).map(r=>[r[1],r[3]%12,r[4]].join('.')));
 a.equal(unique.size,432);
 return out;
}
function expand(table,n){
 let v=[];
 for(let [x,y] of table){
   a(Number.isSafeInteger(x)&&Number.isSafeInteger(y)&&x>0&&y>0&&y<=170&&x>(v.at(-1)??0));
   for(let i=0;i<y;i++)v.push(x);
 }
 a(v.length>0&&v.length<=170);a.equal(sum(v),n);return v;
}
function mark(r){
 const m=r.markers;
 if(!r.tag.startsWith('d')){a.equal(m,null);return null;}
 a.deepEqual(Object.keys(m).sort(),['changed','entry','exit','groups','span_ns']);
 const span=m.span_ns;
 a(Number.isSafeInteger(span)&&span>0&&span<=Math.min(r.event_ns,r.wall_ns)+200000);
 const x=expand(m.entry,r.grid),y=expand(m.exit,r.grid);
 a(Number.isInteger(m.changed)&&m.changed>=0&&m.changed<=r.grid);
 if(m.changed){a.deepEqual(m.groups,[]);return null;}
 a.deepEqual(x,y);
 const expected=48/r.warps;
 const ranges=m.groups;
 a.deepEqual(ranges.map(q=>q.slice(0,2)),m.entry);
 const win=[];
 for(const [k,n,lo,s,e,b,total] of ranges){
   for(const bnd of [lo,s,e,b]){
      a.equal(bnd.length,3);a(bnd.every(Number.isSafeInteger));const [l,mid,h]=bnd;
      a(0<=l&&2*l<=mid&&mid<=2*h);
      if(n<=2)a.equal(l+h,mid);if(n===1)a.equal(h,l);
   }
   a(lo.every((l,j)=>l<=s[j]&&s[j]<e[j]));
   a(e[2]<=span&&b[0]>0&&b[2]<=k*span&&Number.isSafeInteger(total));
   a((n-1)*b[0]+b[2]<=total&&total<=(n-1)*b[2]+b[0]);
   if(k===1)a.deepEqual(s,lo);
   if(e[2]===span)win.push(k);
 }
 a(win.length&&Math.min(...ranges.map(q=>q[2][0]))===0);
 if(x.length!==170)return null;
 const peak=Math.max(...x),greater=ranges.filter(r=>r[0]>expected);
 const latest=Math.max(...ranges.filter(q=>q[0]<=expected).map(q=>q[4][2]));
 return {extra:peak-expected,count:x.filter(v=>v>expected).length,lastOver:win.every(q=>q>expected),
        lastMax:win.every(q=>q===peak),spread:span-latest,margin:greater.length?Math.min(...greater.map(q=>q[4][0]))-latest:null};
}
function rates(active,tag,expected){
 const select=rows=>rows.filter(r=>r.tag===tag);
 let nominate=tag.startsWith('p');
 for(const col of columns)for(let j=0;j<4;j++){
   const keep=active.filter(r=>!j||r.side===j-1);
   const which=select(keep);
   a.equal(which.length,j?12:36);
   const ns=rs=>sum(rs.map(t=>t[col])),t=ns(which),v=expected[col][j];
   a.equal(t,v.ns);
   a(Math.abs(Number(OPS*BigInt(which.length))/(1000*t)-v.TOPS)<1e-9);
   for(const base of ['q0','single']){
      const opp=keep.filter(r=>r.tag===base),u=ns(opp);
      const groups=[2,3,4,5,6,7].map(i=>[ns(opp.filter(r=>r.index===i)),ns(which.filter(r=>r.index===i))]);
      const wins=groups.filter(x=>x[0]>x[1]).length;
      const leave=Math.min(...groups.map(([a,b])=>(u-a)/(t-b)));
      const limit=BigInt(u)*100000n>102244n*BigInt(t)||OPS*BigInt(which.length)*10n>23117824n*BigInt(t);
      const good=u>t&&limit&&wins>=5&&leave>1;
      const ref=v.versus[base];
      a.equal(ref.pass_gate,good);a.equal(ref.faster_inputs,wins);
      a(Math.abs(u/t-ref.ratio)<1e-12&&Math.abs(leave-ref.leave_min)<1e-12);
      if(col!=='with_checks_ns')nominate=nominate&&good;
   }
 }
 return nominate;
}
function subset(rows){
 return {n:rows.length,wall:series(rows.map(t=>t.wall_ns)),event:series(rows.map(t=>t.event_ns)),
    gap:series(rows.map(t=>t.delay)),paired:series(rows.map(t=>t.dw)),paired_event:series(rows.map(t=>t.de)),
    long:rows.filter(t=>t.wall_ns>127e6).length,long_event:rows.filter(t=>t.event_ns>127e6).length,
    disagree:rows.filter(t=>(t.wall_ns>127e6)!==(t.event_ns>127e6)).length,
    pre:sum(rows.map(t=>t.fore)),post:sum(rows.map(t=>t.aft)),cap_batches:rows.filter(r=>r.flag).length};
}
function verify(d,out){
 const order=tags();
 a.equal(d.complete,true);a.equal(d.rows.length,456);a.equal(d.rows.length,order.length);
 a.equal(d.after_release&&d.seen&&d.final_check,true);
 a.deepEqual(d.uploads,d.final_inputs);
 a.equal(d.checkpoints.length,927);
 const all=[];let calls=0,position=0,prior=-1,previous=-1;
 for(let i=0;i<d.checkpoints.length;i++){
    const [t,j]=d.checkpoints[i];a(t>=previous);
    const forced=i<13||i>=925;
    if(forced||t-prior>=205000000){
       a.equal(j,position++);a.equal(d.samples[j].start_ns,t);prior=t;previous=d.samples[j].sample_ns;
    }else{a.equal(j,-1);previous=t;}
    if(!forced){
       const r=d.rows[(i-13)>>1];
       a((i-13)%2?r.end_ns<=t&&previous<=r.checked_ns:r.include_start<=t&&previous<=r.begin_ns);
    }
 }
 a.equal(position,d.samples.length);
 a(d.samples.every(x=>x.C<63&&x.limit===400&&x.enforced===400&&x.W>0&&!(x.flags&232)&&x.compute<.5&&x.external<35));
 for(let [i,q] of d.rows.entries()){
   const r={...q};
   a.deepEqual([r.phase,r.index,r.side,r.pos,r.tag],order[i]);
   const dyn=/^[pd]/.test(r.tag),w=dyn?+r.tag[1]:4;
   const n=['q0','single'].includes(r.tag)?4:1,t=r.tag==='loop'?4:1;
   a.deepEqual([r.count,r.launches,r.grid,r.trips,r.warps,r.words,r.errors,r.boundaries],[4,n,8160/n/t/w,t,w,16711680,0,true]);
   a(r.include_start>(all.at(-1)?.checked_ns??0)&&r.begin_ns>r.include_start&&r.checked_ns>r.end_ns);
   a.equal(r.wall_ns,r.end_ns-r.begin_ns);a.equal(r.with_checks_ns,r.checked_ns-r.include_start);
   a(r.event_ns>0&&r.wall_ns>0&&r.event_ns<12e8&&r.wall_ns<14e8&&999*r.event_ns<=1000*r.wall_ns+2e6);
   r.state=mark(r);calls+=n;
   const points=d.samples.filter(t=>r.include_start<=t.start_ns&&t.sample_ns<=r.checked_ns);
   r.fore=points.filter(q=>q.sample_ns<=r.begin_ns).length;
   r.aft=points.filter(q=>q.start_ns>=r.end_ns).length;
   r.flag=points.some(q=>q.flags&4);a.equal(r.fore+r.aft,points.length);
   if(i>=24){
      const k=12*Math.floor(i/12),against=d.rows.slice(k,k+12).find(t=>t.tag==='single');
      a.equal(against.index,r.index);
      r.dw=r.wall_ns-against.wall_ns;r.de=r.event_ns-against.event_ns;
      const old=all.at(-1);
      r.prev=Number(old.fore+old.aft>0)+Number(old.flag);
      r.delay=r.begin_ns-old.end_ns;
   }
   all.push(r);
 }
 a.equal(calls,684);a.equal(calls,out.launches);
 a.equal(out.words,all.length*16711680);a.equal(out.timed_launches,648);a.equal(out.duration_verdict,null);
 a.equal(sum(all.map(r=>r.aft+r.fore)),d.samples.length-15);
 const active=all.slice(24);let nominated=[];
 for(let tag of names){
    if(rates(active,tag,out.scores[tag]))nominated.push(tag);
    const rr=active.filter(r=>r.tag===tag),panel=out.panels[tag];
    a.deepEqual(subset(rr),panel.total);
    a.deepEqual([0,1,2].map(i=>subset(rr.filter(r=>r.prev===i))),panel.by_preceding_poll);
    if(tag.startsWith('d')){
        a.equal(panel.inconclusive,rr.filter(q=>!q.state).length);
        const groups={};
        for(const k of new Set(rr.flatMap(q=>q.state?[q.state.extra]:[]))){
            const g=rr.filter(q=>q.state?.extra===k),states=g.map(q=>q.state);
            groups[k]={...subset(g),excess_units:series(states.map(q=>q.count)),
             last_excess:sum(states.map(q=>+q.lastOver)),last_maximum:sum(states.map(q=>+q.lastMax)),
             spread:series(states.map(q=>q.spread)),margin:series(states.map(q=>q.margin).filter(q=>q!==null)),
             interval:series(g.map(q=>q.markers.span_ns))};
        }
        a.deepEqual(groups,panel.by_excess);
    }
 }
 const shared=path.join(__dirname,fs.existsSync(path.join(__dirname,'../r64'))?'../r64':'../release/r64');
 const {compare}=require(path.join(shared,'power_interval.cjs'));
 a.deepEqual(compare(d.samples,active[0].include_start,active.at(-1).checked_ns),out.power);
 a.deepEqual(out.nominated,out.timing_eligible?nominated:[]);
 console.log('Checked CTA distribution',all.length,calls,out.words);
}
module.exports={verify,mark,tags};
if(require.main===module){
 const [f,h]=process.argv.slice(2);
 if(f==='--pipe'){
   const t=JSON.parse(fs.readFileSync(0,'utf8'));a(t.synthetic===true);verify(t.trial,t.analysis);
 }else{
   const capture=f?fs.readFileSync(f):read('capture69.json.gz'),out=h?JSON.parse(fs.readFileSync(h)):data('analysis69.json');
   const d=JSON.parse(z.gunzipSync(capture));a.equal(out.capture,sha(capture));
   for(const [name,value] of Object.entries(d.program)){a.equal(path.basename(name),name);a.equal(sha(read(name)),value);}
   a.deepEqual(tags(),data('plan69.json').schedule);
   verify(d,out);
 }
}
