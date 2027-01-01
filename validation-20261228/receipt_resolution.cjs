'use strict';
// Exhaustive count sweep with an independent time projection. Only read local numerical records.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),a=require('node:assert/strict');
const dir=fs.existsSync(path.join(__dirname,'clock_span.cjs'))?__dirname:path.join(__dirname,'../public');
const {projection}=require(path.join(dir,'clock_span.cjs'));
const U=10000000,C=40000000n,work=9007199254740992n,D=86400;
const pads=[0,78956,78957,100000,500000,U,2*U,5*U,30*U,60*U];
const widths=[2522,2700,3600,D];
function ordered(l){
 a(l.every((v,i)=>Number.isSafeInteger(v)&&(!i||l[i-1]<=v)));
}
function diag(left,right,k){
 let best=Infinity;
 for(let n=k-1,j=0;n<right.length;n++,j++){
    const d=right[n]-left[j];if(d<best)best=d;
 }
 a(Number.isSafeInteger(best));return best;
}
function sweep(left,right,ws=work,rate=C){
 ordered(left);ordered(right);a.equal(left.length,right.length);
 a(typeof ws==='bigint'&&ws>0n&&typeof rate==='bigint'&&rate>0n);
 const limits=[-Infinity],dist=[Infinity];
 for(let k=1;k<=left.length;k++){
    dist.push(diag(left,right,k));
    const T=(BigInt(k)*ws-1n)/rate;
    const cap=Number(T);a(Number.isSafeInteger(cap));
    limits.push(cap-dist[k]);
 }
 return {dist,best(pad){
    for(let i=limits.length-1;i;i--)if(limits[i]>=pad)return i;
    return 0;
 }};
}
function count(L,R,W,stop){
 // Is there any start s in [0,stop-W] with R[j]-W <= s < L[i]?
 let i=0,top=0;
 for(let j=0;j<R.length;j++){
   const s=Math.max(R[j]-W,0);
   if(s>stop-W)break;
   while(i<=j&&L[i]<=s)i++;
   top=Math.max(top,j-i+1);
 }
 return top
}
function ledger(root){
 const bytes=f=>fs.readFileSync(path.join(root,f)),read=f=>JSON.parse(f.endsWith('.gz')?z.gunzipSync(bytes(f)):bytes(f));
 const j=fs.existsSync(path.join(root,'jan_meter/endpoint.json'))?'jan_meter/':'jan_meter/snapshots/h2/';
 const procs=read(j+'mining.json.gz').parts;
 const w=procs.findIndex((p,i)=>i&&p.version==='2.24.0'&&procs[i-1].version==='2.23.0'&&procs[i-1].last===p.first);
 a(w>0);const first=procs[w-1].first;
 a.equal(procs[w].first-first,30687);a(procs[w].reports.at(-1)[0]>first+3*D);
 const dates=Array.from({length:3},()=>[0,0,0]),stamps=[];
 for(const p of procs.slice(w-1,w+1)){
    const [last,,ok]=p.reports.at(-1);let seen=0;
    for(const [t,tag] of p.outcomes){
       if(tag==='ok')seen++;
       const dt=t-first;
       if(dt<=0||dt>3*D)continue;
       const d=dates[Math.floor((dt-1)/D)];
       if(tag==='ok'){a(t<=last&&seen<=ok);d[0]++;stamps.push(dt)}
       else if(tag==='stale')d[1]++;
       else {a(['closed','error'].includes(tag));d[2]++}
    }
    a(seen>=ok);
 }
 a.deepEqual(dates,[[2654,6,1],[2697,11,7],[2747,5,15]]);ordered(stamps);
 return {dates,stamps,procs:procs.slice(w-1,w+1),first,clock:read('steady/clock_fields-0.json')};
}
function run(root){
 const {dates,stamps,procs,first,clock}=ledger(root),N=3*D;
 a.equal(clock.unit,U);a.equal(clock.duration,N);
 const events=clock.events.map(e=>[e.old,e.new]);
 const {map,elapsed}=projection(events,N*U);
 const p=stamps.map(v=>map(v*U)),l=p.map(x=>x[0]),r=p.map(x=>x[1]);
 a(l.every((x,i)=>x<=r[i]));
 const both=sweep(l,r),some=sweep(r,l),raw=sweep(stamps,stamps.map(x=>x+1),work,400000000000000n);
 // For whole seconds the comparison can be non-strict. Here none of the
 // positive integer counts <= ledger size has an integral duration budget.
 a(stamps.every((_,i)=>(BigInt(i+1)*work)%400000000000000n!==0n));
 const k=raw.best(0),width=Number(BigInt(k)*work/400000000000000n);
 const sum=new Uint32Array(N+1);
 for(let t of stamps)sum[t]++;
 let peak=0,hits=0,end=0;
 for(let s=1;s<=N;s++){
   sum[s]+=sum[s-1];
   if(s>=width){const n=sum[s]-sum[s-width];
      if(n>=k){hits++;end=s}peak=Math.max(peak,n)}
 }
 a.equal(peak,k);a.equal(hits,1);
 let area=0,covered=0;
 for(let proc of procs){
    const rows=proc.reports;
    for(let i=rows.length-1;i>0;i--){
       const [t,v]=rows[i],u=rows[i-1][0];
       for(let s=Math.max(u+1,first+end-width+1);s<=Math.min(t,first+end);s++){a(Number.isInteger(v));area+=v;covered++}
    }
 }
 a.equal(covered,width);a.equal(area,7226670);
 const bands=pads.map(pad=>{
    const L=l.map(t=>t-pad),H=r.map(t=>t+pad);
    function row(A,B,n){
       const limit=Number(BigInt(n)*work/C);a(limit>0);
       a(count(A,B,limit,elapsed)>=n);
       return [n,...widths.map(w=>count(A,B,w*U,elapsed))];
    }
    return {pad_ticks:pad,contained:row(L,H,both.best(2*pad)),possible:row(H,L,some.best(-2*pad))};
 });
 const edge=Number((BigInt(k)*work-1n-C*BigInt(both.dist[k]))/(2n*C));
 const out={schema:'receipt-resolution-1',seconds:N,daily:dates,receipts:stamps.length,events:events.length,
 ambiguous:p.filter(x=>x[2]>1).length,correction_ticks:N*U-elapsed,work:String(work),per_tick:Number(C),
 tick_hz:U,integer:[width,k,N-width+1,hits,peak],display_area_tenths:area,min_full_span_ticks:both.dist[k],
 min_possible_span_ticks:some.dist[k],last_pad_ticks:edge,widths_s:widths,bands,payout:null};
 a.deepEqual(out,JSON.parse(fs.readFileSync(path.join(__dirname,'receipt_resolution.json'))));
 console.log('All sizes and second-grid starts verified',out.receipts,out.integer,out.last_pad_ticks);
 return out;
}
if(require.main===module)run(process.argv[2]);
module.exports={sweep,count,ledger,run};
