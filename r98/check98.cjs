'use strict';
// Replay with BigInt products. For each source traverse timing records first.
const fs=require('node:fs'),zlib=require('node:zlib'),crypto=require('node:crypto'),path=require('node:path');
const ok=require('node:assert/strict'),eq=ok.deepStrictEqual;
const root=fs.existsSync(path.join(__dirname,'../r65'))?path.join(__dirname,'..'):path.join(__dirname,'../release');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const sources={
  65:'5097b6a87f9207c34cb76446c5610d157c88c1980c410434d5cdefd69fe5163c',
  71:'287f117a0387f84a983e52d8f1ce74b092722f57f6e125f8ef6731ed3e0e42dc',
  78:'0019ef1502dc99a1f16958bd91635b84a9773325a95421985c6ac487bf700a31'};
const clocks=['event_ns','wall_ns'],T=2139095040n,nSM=170n,ops=T*32768n,goal=3352n,M=1000000n,B=1000000000n;
function source(n){
 const file=path.join(root,'r'+n,'capture'+(n===65?'':n)+'.json.gz');
 const bytes=fs.readFileSync(file);
 eq(sha(bytes),sources[n]);return JSON.parse(zlib.gunzipSync(bytes));
}
function recover(n,p){
 const rows=p.rows.slice(12),trip=n!==65;
 for(const key of ['complete','after_release','final_check'])eq(p[key],true);
 const groups=p.groups;
 eq(groups.length,n===78?48:36);eq(rows.length,groups.length*(trip?48:16));
 const entries=[],rest=[];
 const names=(n===78?'free q0 half level':'q0 p16t0321u32 xv32O3 c8x64').split(' ');
 const metrics=['sm__cycles_elapsed.sum','sm__cycles_active.sum','sm__inst_executed_pipe_tensor.sum'];
 let prior=0;
 for(const [pos,r] of rows.entries()){
    const col=pos%16,g=Math.floor(pos/(trip?48:16)),v=groups[g];
    eq(r.slot,col);ok(Number.isSafeInteger(r.index)&&r.index>=3&&r.index<=8&&names.includes(r.tag));
    const measured=v!==null&&(!trip||Math.floor(pos/16)%3===1);
    eq(r.phase,measured?'profiled':'plain');
    eq([r.words,r.errors,r.boundaries],[4177920,0,true]);
    const {begin_ns:b,end_ns:e,include_start:l,checked_ns:h,event_ns:y,wall_ns:t}=r;
    ok([b,e,l,h,t,y].every(Number.isSafeInteger)&&l>=prior&&b>=l&&e-b===t&&h>=e&&t>=y&&y>0);
    prior=h;
    if(!measured)continue;
    const same=x=>x.slot===col&&x.index===r.index&&x.tag===r.tag&&x.phase==='plain';
    let controls=trip?[rows[pos-16],rows[pos+16]]:rows.filter(same);
    eq(controls.length,trip?2:1);ok(controls.every(same));
    const times=clocks.map(k=>[r[k],...controls.map(x=>x[k])]);
    eq([v.passes,v.dropped,v.manual,v.planned.length,v.raw.length,v.event_ns.length],[1,0,true,16,16,16]);
    const record=v.raw[col],size=v.metrics.length,x=record.counters;
    ok([3,5].includes(size)||size===1&&n===71);
    eq(v.metrics.slice(0,3),metrics.slice(0,size));eq(x.length,size);
    const label='x'+String(col).padStart(2,'0')+'_'+r.tag+'_'+r.index+'_'+col;
    eq([v.planned[col],record.name,v.event_ns[col]],[label,label,y]);
    ok(x.every(v=>Number.isFinite(v)&&v>=0&&v<2**53)&&x.slice(0,3).every(Number.isSafeInteger));
    ok(x[0]>0&&(size===1||x[0]>=x[1]&&x[1]>0&&BigInt(x[2])===T));
    (size===1?rest:entries).push([[n,g,col,r.index,r.tag],x.slice(0,3),times]);
 }
 eq(entries.length,n===65?480:384);eq(rest.length,n===71?96:0);
 for(let tag of names)eq(entries.filter(r=>r[0][4]===tag).length,entries.length/4);
 for(let i=3;i<=8;i++)eq(entries.filter(r=>r[0][3]===i).length,entries.length/6);
 return [entries,rest];
}
const div=([x,y],[a,b])=>[x*b,y*a];
const mul=([x,y],[a,b])=>[x*a,y*b];
const round=([a,b],s=M)=>Number((2n*a*s+b)/(2n*b));
const ceil=([a,b],s=M)=>Number((a*s+b-1n)/b);
const better=([a,b],[x,y])=>a*y>b*x;
function extremum(rows,f){
 let winner=rows[0],v=f(winner);
 for(let r of rows){
   const candidate=f(r);
   if(better(candidate,v)){v=candidate;winner=r}
 }
 return winner;
}
function features([at,[e,a],t],j){
 const [tm,...refs]=t[j].map(BigInt);
 const durations=[[tm,1n],[refs.reduce((a,b)=>a+b),BigInt(refs.length)],[refs.reduce((a,b)=>a<b?a:b),1n]];
 let U=durations.map(([ns,w])=>[1000n*BigInt(e)*w,nSM*ns]);
 if(a===undefined)return {U};
 const V=[T,BigInt(a)],H=[BigInt(a),BigInt(e)];
 const D=durations.map(([ns,m])=>[ops*m,1000n*ns]);
 const Y=D.map(d=>div(d,H));
 return {at,U,V,H,D,Y,r:div(durations[0],durations[2])};
}
const scale=[nSM*32768n,M],sgoal=[goal,1n];
const product=(x,y)=>mul(scale,mul(x,y));
function model(rows,skip,k){
 const rate=r=>r.U[k],v=r=>r.V;
 const x=extremum(rows,rate),y=extremum(rows,v);
 const a=extremum(rows,r=>r.D[k]),b=extremum(rows,r=>r.Y[k]);
 const p=product(rate(x),y.V),target=div(sgoal,p);
 const point=r=>({at:r.at,raw:round(r.D[k]),active:round(r.Y[k]),cycles:round(rate(r)),per_billion:round(r.V,B),util_ppm:round(r.H)});
 function drop(n){
   const t=rows.filter(r=>n>10?r.at[0]!==n:r.at[3]!==n);
   return round(product(rate(extremum(t,rate)),extremum(t,v).V));
 }
 const limits=[b.Y[k],[2375n,1n],[3000n,1n],sgoal],hits=[0,0,0,0];
 // Enumerate all ordered combinations. Reduce vertical coordinates to T/A
 // and absorb the common numerator T into the horizontal term.
 for(const q of rows){
    const [nx,dx]=mul(mul(rate(q),scale),[T,1n]);
    const caps=limits.map(([nl,dl])=>(nx*dl)/(dx*nl));
    for(const w of rows){
       const A=w.V[1];
       for(let u=0;u<4;u++)if(A<=caps[u])hits[u]++;
    }
 }
 let low=0n,high=BigInt(ceil(target))+M;
 while(high-low>1n){
    let mid=(low+high)>>1n;
    if(mid*mid*target[1]>=M*M*target[0])high=mid;else low=mid;
 }
 return {direct:point(a),same:point(b),horizontal:point(x),vertical:point(y),
   mixed:round(p),mixed_with_E_only:round(product(rate(extremum(rows.concat(skip),rate)),y.V)),
   hits,omit:[65,71,78,3,4,5,6,7,8].map(drop),
   need_per_billion:ceil(div(sgoal,mul(scale,rate(x))),B),need_cycles:ceil(div(sgoal,mul(scale,y.V))),
   factor_ppm:ceil(target),both_ppm:Number(high),mixtures:rows.length**2};
}
function verify(){
 const s=[65,71,78].map(n=>recover(n,source(n))),records=s.flatMap(v=>v[0]),others=s.flatMap(v=>v[1]);
 const doc={sources,position_digest:sha(JSON.stringify([records,others])),counts:[records.length,others.length],
   sm:Number(nSM),operations:Number(ops),tensor:Number(T),goal:Number(goal),new_device_result:false,device_bound:false,clocks:{}};
 for(const [j,k] of clocks.entries()){
   const a=records.map(t=>features(t,j)),b=others.map(t=>features(t,j)),models={};
   for(let [i,name] of ['counted','paired','shorter'].entries())models[name]=model(a,b,i);
   const worst=extremum(a,r=>r.r);
   const raw=product(extremum(a,r=>r.U[0]).U[0],extremum(a,r=>r.V).V);
   const points=a.map(r=>[r.at[0],r.at[3],r.at[4],round(r.V,B),round(r.H),...r.U.map(v=>round(v))]);
   doc.clocks[k]={models,
       unpaired:{at:worst.at,ratio_ppm:round(worst.r),product:round(mul(worst.r,raw)),admissible:false},
       plot_digest:sha(JSON.stringify(points))};
 }
 return doc;
}
if(require.main===module){
 const d=verify();
 eq(d,JSON.parse(fs.readFileSync(path.join(__dirname,'joint98.json'))));
 console.log('R98 six exhaustive sets',d.counts,d.clocks.event_ns.models.shorter.mixed);
}
module.exports={source,recover,verify,features,model};
