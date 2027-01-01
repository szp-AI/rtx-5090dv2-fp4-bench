'use strict';
// Second calculation using integer nanoseconds, stream-wise classification and
// disjoint 4-period groups anchored to the first planned boundary.
const a=require('node:assert/strict');
const abs=x=>x<0n?-x:x,N=1000000000n;
function live(x,time) {
 if (!x || x.ok!==1 || x.pool_online!==1) return false;
 for (const k of ['mono_ns','finished_ns','utc_ns','share_work']) a(typeof x[k]==='bigint' && x[k]>=0n);
 for (const k of ['accepted','invalid','uptime','hps']) a(Number.isSafeInteger(x[k])&&x[k]>=0);
 a(x.hps>0&&x.finished_ns>=x.mono_ns&&x.share_work===2n**53n);
 return abs(x.utc_ns-time)*5n<=N && (x.finished_ns-x.mono_ns)*2n<=N;
}
function table() {
 let o={};
 for (const k of ['low','middle','high']) o[k]={periods:0,main:0,other:0,hps:'0',min:null,max:null,accepted:0,invalid:0,stable:0,stable_hps:'0'};
 return o
}
function study(samples,states,begin,first,periods) {
 for (const k of [first,begin,periods]) a(Number.isSafeInteger(k)&&k>=0);
 a(periods>0&&periods%4===0);
 const time=new Map(),measured=new Map(),good=new Set(),validSeq=new Set();
 let last=-1,lastExit=-1n;
 for (let row of samples){
    a.equal(row.length,8);
    const [k,shift,tick,span,...u]=row;
    a(Number.isSafeInteger(k)&&last<k&&k<=periods*6);
    a([shift,tick,span].every(t=>typeof t==='bigint'));
    a(span>=0n&&tick>lastExit&&(k>0||tick===0n));
    a(u.every(x=>Number.isSafeInteger(x)&&x>=0&&x<1e11));
    const wall=BigInt(k*5)*N+shift;
    if(abs(shift)*5n<=N&&span*10n<=N)good.add(k);
    if (last+1===k&&last>=0&&good.has(last)&&good.has(k)) {
       const [w,t]=time.get(last);
       const gap=tick-t;
       if (gap*5n>=24n*N && gap*5n<=26n*N && abs(wall-w-gap)*20n<=N) validSeq.add(k)
    }
    time.set(k,[wall,tick]);measured.set(k,u);last=k;lastExit=tick+span;
 }
 const api=new Map;
 for(const q of states) {
    a(Number.isSafeInteger(q.n)&&q.n>=0&&!api.has(q.n));api.set(q.n,q);
 }
 const out={schema:'same-3d-1',periods,readings:samples.length,valid:0,
    rejected:{counters:0,status:0,both:0},disagree:0,A:table(),B:table()};
 let block;
 for(let j=1;j<=periods;j++){
    if(j%4===1) block=[[],[]];
    let good=true,sums=[0,0,0,0];
    for(let k=6*j;k>6*j-6;k--){
       if(!validSeq.has(k)){good=false;break}
       sums=sums.map((x,i)=>x+measured.get(k)[i]);
    }
    const t=BigInt(begin+30*j)*N,p=api.get(first+j-1),q=api.get(first+j);
    let ok=live(p,t-30n*N)&&live(q,t);
    if (ok) {
        for (const k of ['uptime','invalid','accepted']) if(q[k]<p[k])ok=false;
        if(abs((p.utc_ns-p.mono_ns)-(q.utc_ns-q.mono_ns))*20n>N)ok=false;
    }
    if(!(ok&&good)){
        ++out.rejected[good?'status':ok?'counters':'both'];
        continue
    }
    out.valid++;
    for(let c of [0,1]){
       const u=sums[2*c],v=sums[2*c+1],label=v>6000000?(v<18000000?'middle':'high'):'low';
       const stats=(c===0?out.A:out.B)[label];
       block[c].push(label);
       stats.periods++;stats.main+=u;stats.other+=v;
       stats.hps=String(BigInt(stats.hps)+BigInt(q.hps));
       stats.min=Math.min(stats.min??q.hps,q.hps);stats.max=Math.max(stats.max??q.hps,q.hps);
       stats.accepted+=q.accepted-p.accepted;stats.invalid+=q.invalid-p.invalid;
       if(block[c].length===4&&new Set(block[c]).size===1){
          stats.stable++;stats.stable_hps=String(BigInt(stats.stable_hps)+BigInt(q.hps));
       }
    }
    if(block[0].at(-1)!==block[1].at(-1)) out.disagree++;
 }
 out.enough=['A','B'].every(k=>Math.min(out[k].low.periods,out[k].high.periods)>=10);
 return out;
}
module.exports={study};
