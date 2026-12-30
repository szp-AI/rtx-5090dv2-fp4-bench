'use strict';
// Recount with ranked frequency tables and integer cross products.
const ok=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),z=require('node:zlib');
const read=v=>fs.readFileSync(v);
const local=s=>read(path.join(__dirname,s));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const unzip=f=>z.gunzipSync(read(f));
const data='fb5cb462cc028f68857f8f8e96e0bc431789c4aafd23ebe7175644f5d5876404';
const scale=1000000n,work=1n<<53n;
function qinterval(x,d){
 const a=x>=0n?x/d:-((-x+d-1n)/d),b=a+BigInt(a*d!==x);
 return [Number(a),Number(b)];
}
function condition(old,now,ans){
 const n=old+now;
 ok.deepEqual(ans.ratio_ppm,qinterval(BigInt(now)*scale,BigInt(old)));
 let term=1n,tail=1n;
 for(let j=1;j<=Math.min(old,now);j++)tail+=(term=term*BigInt(n-j+1)/BigInt(j));
 const den=2n**BigInt(n);
 ok.deepEqual(ans.two_sided_ppb,qinterval(10n**9n*(tail*2n<den?2n*tail:den),den));
 // Start from zero new-version receipts. Evaluate both tails around the claimed endpoints.
 function cdf(count,rate){
    const u=BigInt(rate);
    const denom=(scale+u)**BigInt(n);
    let part=scale**BigInt(n),total=part;
    for(let j=1;j<=count;j++){
       part=(part*BigInt(n-j+1)*u)/(BigInt(j)*scale);
       total+=part;
    }
    return [40n*total,denom];
 }
 const [l,h]=ans.conditional_ratio95_ppm;
 for(const i of [l,l+1]){
   const [x,y]=cdf(now-1,i);
   ok.equal(x<=39n*y,i===l+1);
 }
 for(const i of [h-1,h]){
   const [x,y]=cdf(now,i);
   ok.equal(x<y,i===h);
 }
}
function take(hist,n,descending){
 let left=n,result=0;
 const keys=Array.from(hist.keys()).sort((a,b)=>descending?b-a:a-b);
 for(const k of keys){
   const count=Math.min(left,hist.get(k));result+=k*count;left-=count;
 }
 ok.equal(left,0);return result;
}
const sum=v=>v.reduce((x,y)=>x+y,0);
function match(h,mask){
 const cells=new Map(),count=[0,0];
 for(let version=0;version<2;version++){
    for(const a of h[version]){
        const key=a.slice(0,4).map((x,j)=>(mask&(1<<j))?String(x):'_').join(',');
        if(!cells.has(key))cells.set(key,[new Map(),new Map()]);
        const f=cells.get(key)[version];
        f.set(a[4],(f.get(a[4])??0)+a[5]);
        count[version]+=a[5];
    }
 }
 const lo=[0,0],hi=[0,0];
 let groups=0,pairs=0;
 for(const both of cells.values()){
    const k=Math.min(...both.map(g=>sum(Array.from(g.values()))));
    if(!k)continue;
    groups++;pairs+=k;
    for(let side=0;side<2;side++){
       lo[side]+=take(both[side],k,false);hi[side]+=take(both[side],k,true);
    }
 }
 ok(pairs>0);
 const lower=lo[1]-hi[0],upper=hi[1]-lo[0];
 return {mask,groups,pairs,unpaired:count.map(k=>k-pairs),old_dTH_sum:[lo[0],hi[0]],new_dTH_sum:[lo[1],hi[1]],
   delta_dTH_sum:[lower,upper],delta_micro_THS:[qinterval(100000n*BigInt(lower),BigInt(pairs))[0],qinterval(100000n*BigInt(upper),BigInt(pairs))[1]]};
}
function localCheck(args,obj){
 ok.equal(args.length,3);
 const [a,b,c]=args,buf=unzip(a);
 ok.equal(sha(buf),'15d0405e707cccbf8f7af4f9a3c702b4e6963fa8405b09d1f43303a57cc19bef');
 const ref=JSON.parse(buf).parts,history=read(b);
 ok.equal(sha(history),'bde7fab23e10f5221aeadbbc28f63525ece204135b3b7a6a53144d49e9146d67');
 const old=JSON.parse(history),recent=JSON.parse(unzip(c)).add[2];
 const origin=old[0].reports[0][0]-383736;
 ok.equal(ref[54].a,718151);
 ok.equal(ref[54].a,recent.a-origin);
 const windows=[[51,old.at(-1),718151-86400],[54,recent,718151]];
 for(const v of obj.arms){
   const sets=windows.map(([k,q,base],j)=>{
       const src=ref[k];
       ok.equal(src.a,q.a-origin);ok.equal(src.v,obj.versions[j]);
       ok.deepEqual(q.events.filter(([t])=>t-origin<=src.z).map(([t,n])=>[t-origin,['accepted','stale','invalid','ERROR'].indexOf(n)]),src.events);
       const events=src.events.filter(([t])=>base<t&&t<=base+v.seconds);
       ok.deepEqual([0,1,2,3].map(code=>events.filter(x=>x[1]===code).length),v.events[j]);
       const rows=[];
       for(let [i,[u,l,m,yes,bad,rate]] of src.reports.entries()){
          const [stamp,value,okCount,reject,C,fan,W,mem,sm,mv]=q.reports[i];
          ok.deepEqual([stamp-origin,q.report_prefix[i],q.report_prefix[i],okCount,reject,value===null?null:Math.round(10*value)],[u,l,m,yes,bad,rate]);
          if(base<u&&u<=base+v.seconds){
             ok.equal(mem,13801);ok.equal(fan,57);ok(rate>0);
             rows.push([sm,W,mv,C,rate]);
          }
       }
       return rows;
   });
   const levels=[0,1,2,3].map(i=>[...new Set(sets.flat().map(a=>a[i]))].sort((a,b)=>a-b));
   for(let j=0;j<2;j++){
       const expected=sets[j].map(r=>r.map((x,k)=>k===4?x:levels[k].indexOf(x)).join(',')).sort();
       const got=v.histograms[j].flatMap(r=>Array(r[5]).fill(r.slice(0,5).join(','))).sort();
       ok.deepEqual(expected,got);
   }
 }
}
function check(args=[]){
 const raw=local('counts109.json');ok.equal(sha(raw),data);
 const q=JSON.parse(raw),a=JSON.parse(local('summary109.json'));
 ok.equal(a.source,data);ok.equal(a.decision_24h,null);ok.equal(a.causal_claim,false);
 ok.deepEqual(q.versions,['v2.23.0','v2.24.0']);ok.deepEqual([q.memory_MHz,q.fan_percent,q.observed_only,q.pool_reconciled],[13801,57,true,false]);
 if(args.length)localCheck(args,q);
 ok.deepEqual(q.arms.map(s=>s.seconds),[37515,37559]);ok.equal(a.estimates.length,2);
 for(let [j,v] of q.arms.entries()){
    const x=a.estimates[j],s=v.seconds,h=v.histograms;
    ok.equal(s,x.duration_s);ok.equal(x.needed,Number((400000000000000n*BigInt(s)+work-1n)/work));
    ok.equal(x.observed_delta,v.events[1][0]-v.events[0][0]);
    for(let i=0;i<2;i++){
       const n=sum(h[i].map(row=>row[5])),d=sum(h[i].map(row=>row[4]*row[5]));
       const temps=h[i].map(row=>row[4]);
       const [accepted,stale,invalid,errors]=v.events[i];
       ok.deepEqual(x.display[i],{version:q.versions[i],headers:n,min_max_dTH:[Math.min(...temps),Math.max(...temps)],
          mean_micro_THS:qinterval(BigInt(d)*100000n,BigInt(n)),at_goal:sum(h[i].filter(row=>row[4]>=4000).map(row=>row[5])),
          accepted,stale,invalid,errors,receipt_micro_THS:qinterval(BigInt(accepted)*work,BigInt(s)*scale)});
    }
    condition(...v.events.map(t=>t[0]),x.inference);
    ok.deepEqual(x.matches,Array.from({length:16},(_,i)=>match(h,i)));
 }
 return [a.estimates.length,32,a.estimates[0].matches[15].pairs,Boolean(args.length)];
}
if(require.main===module)console.log('Windows, strata designs, strict overlap, local data check',check(process.argv.slice(2)));
module.exports={check,match,condition};
