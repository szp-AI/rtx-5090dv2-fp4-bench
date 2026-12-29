const a=require("node:assert/strict"),crypto=require("node:crypto"),hash=w=>crypto.createHash("sha256").update(JSON.stringify(w)).digest('hex');
const labels=['q0','m3','p4','p1','m2','m12','p6','m1','fused','m4','p3','p12','m6','p2'];
let n=0,out=[],r=new Uint8Array(4177920);
for(let round=0;round<3;round++){
 let pos=[],pairs=new Set;
 for(let j=0;j<14;j++){
 const order=[0,1,-1,2,-2,3,-3,4,-4,5,-5,6,-6,7].map(k=>labels[(42+round*3+5*j+k)%14]);if(round===1)order.reverse();
 const input=3+(14*round+j)%6;pos.push(order);
 for(let i=0;i<14;i++){
 const t=order[i];out.push([round,j,input,i,t]);
 if(i)pairs.add(order[i-1]+'|'+t);
 }
 }
 a.equal(pairs.size,182);
 for(let h=0;h<14;h++)a.equal(new Set(pos.map(v=>v[h])).size,14);
}
for(let t of labels){
 const width=t==='q0'?4:t==='fused'?12:Number(t.slice(1)),grid=2040/width;
 for(let b=0;b<grid;b++)for(let v=0;v<32*width;v++){
 const k=b*width*32+v,w=Math.floor(k/32)%4,tile=Math.floor(k/128),l=v%32;
 for(let y=0;y<16;y++)for(let c=0;c<4;c++){
   let row=16*(Math.floor(w/2)*4+Math.floor(y/4))+Math.floor(l/4)+8*Math.floor(c/2),col=8*((w%2)*4+y%4)+2*(l%4)+c%2;
   if(row<0||row>=128||col<0||col>=64)throw Error('perm');
   const index=tile*8192+row*64+col;
   if(index>=4177920)throw Error('offset');r[index]++;
 }
 }
 a.equal(r.length,4177920);a(r.every(z=>z===1));r.fill(0);n++;
 for(let j=3;j<=8;j++)a.equal(out.filter(z=>z[2]===j&&z[4]===t).length,7);
}

const fs=require('node:fs'),z=require('node:zlib'),path=require('node:path');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const file=k=>fs.readFileSync(path.join(__dirname,k));
const plan=JSON.parse(file('plan72.json')),build=JSON.parse(file('images72.json'));
a.equal(hash(out),'0230aaf70dc79fa02cf16100e5118e22c35c22281f0dffbdbf4633cfdf3696bc');
a.deepEqual(plan.order,out);
const ops=70093866270720n;
a.equal(plan.ops,Number(ops));a.equal(plan.words,4177920);
a.equal(build.device,false);
for(const [tag,key] of Object.entries(build.images)){
 a.equal(key.image,({q0:'65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30',fused:'d4c0f5ec3dd94ca914df90f3c7d79de2727ea3b5027db613692fbbb07e3ef7ae',flex:'890f996a3c6e590bf9ded69d093c5290811d5d762f388baf2720653f6823589e'})[tag]);
 a.deepEqual(key.proof.loops.map(k=>k.mma),[256,16]);
 a.equal(key.reg,tag==='fused'?136:134);
 a.equal(key.proof.stores,tag==='flex'?68:64);
}
const schedule=[];
for(let i=0;i<3;i++)for(let [k,t] of labels.entries())schedule.push([i?'warm':'layout',-1,i,i,k,t]);
schedule.push(...out.map(z=>['score',...z]));
const sum=q=>q.reduce((a,b)=>a+b,0);
const sorted=q=>q.slice().sort((a,b)=>a-b);
const safe=x=>Number.isSafeInteger(x)&&x>=0;
function stats(x){
 const m=sorted(x);return [m.length,m[0],m[Math.floor((m.length-1)/2)]+m[Math.floor(m.length/2)],m.at(-1),sum(m)];
}
function checkFive(v,n){
 a.equal(v.length,5);a(v.every(safe));
 const [k,l,m,h,t]=v;a.equal(k,n);a(l*2<=m&&m<=2*h);
 a((k-1)*l+h<=t&&l+(k-1)*h>=t);if(k%2)a.equal(m%2,0);
 // For fixed endpoints and central pair, attainable sums lie between these two envelopes.
 if(k===2){a.equal(m,t);a.equal(m,l+h);}
 if(k>=3){
  let j=k>>1,low=Math.floor(m/2),high=m-low;
  if(k%2){a(j*l+j*high+h<=t&&t<=l+j*low+j*h);}
  else{a((j-1)*l+low+(j-1)*high+h<=t&&t<=l+(j-1)*low+high+(j-1)*h);}
 }
}
function markers(tag,z){
 if(!tag.startsWith('m')){a.equal(z,null);return;}
 let width=Number(tag.substring(1)),b=2040/width;
 a.equal(z.blocks,b);a(safe(z.moved)&&z.moved<=b&&safe(z.distinct)&&z.distinct>0&&z.distinct<=b);
 for(let v of [z.starts_ns,z.ends_ns,z.elapsed_ns])checkFive(v,b);
 a(z.elapsed_ns[1]>0&&z.span>=z.elapsed_ns[3]&&z.starts_ns[3]<z.span);
 a.equal(z.starts_ns[1],0);a.equal(z.ends_ns[3],z.span);a.equal(z.starts_ns[4]+z.elapsed_ns[4],z.ends_ns[4]);
 a.equal(typeof z.usable,'boolean');if(!z.usable)return;
 a.equal(z.moved,0);let bins=new Map(z.distribution);
 a.equal(bins.size,z.distribution.length);
 a.deepEqual([...bins.keys()],sorted([...bins.keys()]));
 a.equal(sum([...bins.values()]),z.distinct);
 a.equal(sum(z.distribution.map(([x,c])=>{a(safe(x)&&x&&safe(c)&&c);return x*c})),b);
 a(z.latest.length>0);a.deepEqual(z.latest,sorted(z.latest));
 for(const x of z.latest){a(bins.get(x)>=1);bins.set(x,bins.get(x)-1);}
 checkFive(z.cycles,b);checkFive(z.effective_kHz,b);checkFive(z.within_range_kHz,z.distinct);
 a(z.cycles[1]>0&&z.cycles[3]<2**35);
 const rate=Number(BigInt(z.cycles[4])*1000000n/BigInt(z.elapsed_ns[4]));
 a(z.effective_kHz[1]<=rate&&rate<=z.effective_kHz[3]);
 return z.distinct===170&&z.distribution.length===1&&z.distribution[0][0]===12/width?'balanced':'other';
}
function totals(a1,key){
 return sum(a1.map(v=>key==='checked'?v.checked_ns-v.include_start:v[key+'_ns']));
}
function compare(base,y,k){
 const x=totals(base,k),t=totals(y,k),wins=[],omits=[];
 for(let i=3;i<9;i++){
   const diff=z=>totals(z.filter(w=>w.index===i),k);
   wins.push(diff(base)>diff(y));
   omits.push((x-diff(base))/(t-diff(y)));
 }
 const hits=wins.filter(Boolean).length,loo=Math.min(...omits);
 const above_screen=ops*BigInt(y.length)*10n>=23117824n*BigInt(t)&&BigInt(x)*100000n>=BigInt(t)*102244n&&hits>=5&&loo>1;
 return {n:y.length,ns:t,TOPS:Number(ops*BigInt(y.length))/(1000*t),vs_q0:x/t,faster:hits,leave_min:loo,above_screen};
}
function timing(v){
 if(!v.length)return null;
 const rates=v.map(x=>Number(BigInt(x.markers.cycles[4])*1000000n/BigInt(x.markers.elapsed_ns[4])));
 return {n:v.length,span_ns:stats(v.map(x=>x.markers.span)),weighted_kHz:stats(rates),
   event_minus_span:stats(v.map(x=>x.event_ns-x.markers.span)),launches_over_32ms:v.filter(x=>x.wall_ns>32000000).length,
   work_TOPS:Number(ops*BigInt(v.length))/(1000*totals(v,'wall'))};
}
function test(rows,results,copies=1){
 let prev=0,excess=0;
 a.equal(rows.length,copies*630);
 const loc=rows.map((r,i)=>{
  a.deepEqual([r.phase,r.rep,r.group,r.index,r.slot,r.tag],schedule[i%630]);
  a.deepEqual([r.words,r.errors,r.guard],[4177920,0,true]);
  for(const [k,x] of Object.entries(r))if(!['phase','tag','markers','guard'].includes(k))a(Number.isSafeInteger(x));
  a(prev<r.include_start&&r.include_start<r.begin_ns&&r.begin_ns<r.end_ns&&r.end_ns<r.checked_ns);
  a(r.include_start<9e10&&r.wall_ns<14e8&&r.event_ns>0&&r.event_ns<12e8);a.equal(r.end_ns-r.begin_ns,r.wall_ns);
  if(999*r.event_ns>1000*r.wall_ns+2e6)excess++;
  prev=r.checked_ns;return markers(r.tag,r.markers);
 });
 const series=rows.filter(r=>r.phase==='score'),scores={},timers={},nominees=[];
 for(let tag of labels){
  const byTag=t=>series.filter(v=>v.tag===t);
  const choose=byTag(tag);
  let pass=tag!=='q0'&&!tag.startsWith('m');
  scores[tag]={};
  for(let key of ['wall','event','checked']){
    scores[tag][key]=[-1,0,1,2].map(rep=>{
      const y=rep<0?choose:choose.filter(r=>r.rep===rep);
      a.equal(y.length,copies*(rep<0?42:14));
      const base=y.map(r=>{
        const i=14*Math.floor(series.indexOf(r)/14);return series.slice(i,i+14).find(b=>b.tag==='q0');
      });
      a.deepEqual(base.map(q=>q.index),y.map(q=>q.index));
      const v=compare(base,y,key);if(key!=='checked')pass=pass&&v.above_screen;
      return v;
    });
  }
  if(pass)nominees.push(tag);
  if(tag.startsWith('m')){
   const bins=t=>choose.filter(r=>loc[rows.indexOf(r)]===t);
   const balanced=bins('balanced'),other=bins('other'),usable=balanced.length+other.length;
   timers[tag]={balanced:timing(balanced),other:timing(other),usable,unusable:42*copies-usable};
  }
 }
 a.deepEqual(scores,results.scores);a.deepEqual(timers,results.timers);a.deepEqual(nominees,results.nominees);
 return excess;
}
function run(d,j){
 a.equal(d.complete&&d.after_release&&d.seen&&d.final_check,true);
 a.equal(d.plan,hash(plan));a.equal(d.images,hash(build));a.equal(d.verified_inputs,18);
 for(let name of ['shape72.py','build72.py','launch72.py','marks72.py','review72.py'])a.equal(d.sources[name],sha(file(name)));
 a.equal(d.device_capacity.q0,3);a.equal(d.device_capacity.fused,1);a.equal(d.device_capacity.flex,d.active_blocks['4']);
 for(let k of [1,2,3,4,6,12]){
  const b=d.active_blocks[k];a(safe(b)&&b>0&&b*k*32*134<=65536);
 }
 const copies=d.repeat?3:1;
 if(d.repeat){
    a.equal(d.repeat.copies,3);a.equal(j.copies.length,3);
    a.equal(d.repeat.initial,sha(file('capture72.json.gz')));
    a.equal(d.sources['repeat72.py'],sha(file('repeat72.py')));
    for(let h=0;h<3;h++)test(d.rows.slice(630*h,630*(h+1)),j.copies[h]);
 }
 const excess=test(d.rows,j,copies);
 a.equal(j.event_excess,excess);a.equal(j.words,copies*630*4177920);a.equal(j.launches,copies*630);a.equal(j.duration,null);
 a.equal(d.checkpoints.length,15+copies*1260);
 let prev=-1,prior=-1,position=0;
 for(let [i,[t,index]] of d.checkpoints.entries()){
    a(t>=prev);
    const forced=i<13||i>=13+copies*1260;
    if(forced||t-prior>=205000000){
       a.equal(index,position++);a.equal(d.samples[index].start_ns,t);prior=t;prev=d.samples[index].sample_ns;
    }else{a.equal(index,-1);prev=t;}
    if(!forced){
       const r=d.rows[(i-13)>>1];
       a((i-13)%2?r.end_ns<=t&&prev<=r.checked_ns:r.include_start<=t&&prev<=r.begin_ns);
    }
 }
 a.equal(position,d.samples.length);
 a(d.samples.every(x=>x.C<63&&x.limit===400&&x.enforced===400&&x.W>0&&!(x.flags&232)&&x.compute<.5&&x.external<35));
 const current=d.samples.slice(12,-1),gap=Math.max(...current.slice(1).map((v,i)=>v.e1_ns-current[i].e0_ns));
 a.equal(gap,j.internal_gap_ns);
 const shared=path.join(__dirname,fs.existsSync(path.join(__dirname,'../r64'))?'../r64':'../release/r64');
 const {compare:energy}=require(path.join(shared,'power_interval.cjs'));
 a.deepEqual(energy(d.samples,d.rows[0].include_start,d.rows.at(-1).checked_ns),j.energy);
 a.equal(j.timing_eligible,excess===0&&gap<=1e9&&j.energy.consistent===true);
 a.deepEqual(j.promoted,j.timing_eligible?j.nominees.filter(t=>copies===1||j.copies.every(q=>q.nominees.includes(t))):[]);
 console.log('R72 verified',j.launches,j.words,j.promoted);
}
if(require.main===module){
 const [a1,b]=process.argv.slice(2);
 if(a1==='--synthetic'||a1==='--triple'){
  const {rows,score,synthetic}=JSON.parse(fs.readFileSync(0,'utf8'));a.equal(synthetic,true);
  a.equal(test(rows,score,a1==='--triple'?3:1),0);a.deepEqual(score.nominees,['p2']);
  console.log('Synthetic schedule, markers and scores reproduced');
 }else{
  const raw=a1?fs.readFileSync(a1):file('capture72.json.gz');
  const res=JSON.parse(b?fs.readFileSync(b):file('analysis72.json'));
  a.equal(res.sha256,sha(raw));const doc=JSON.parse(z.gunzipSync(raw));run(doc,res);
  if(!a1){
    a.equal(res.energy.consistent,false);a.equal(res.timing_eligible,false);
    const b=file('series72.json.gz'),v=JSON.parse(file('pooled72.json'));
    a.equal(v.sha256,sha(b));run(JSON.parse(z.gunzipSync(b)),v);
  }
 }
}
