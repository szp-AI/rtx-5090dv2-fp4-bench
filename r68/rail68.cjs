'use strict';
// Output is aggregate only. Supply a local, sanitized relative power ledger
// with the matching private report series. No activity timeline is exported.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),ok=require('node:assert/strict');
const S=1e9;
const fields='index,enter_ns,energy_ns,exit_ns,delta_mJ,limit_mW,enforced_mW,avg_mW,instant_mW,usage_mW,C,util,sm_mhz,mem_mhz,flags,wall_delta_ns';
const sum=xs=>xs.reduce((n,x)=>n+x,0);
function cube(rows){
 const result={};
 for(const bit of [0,4]){
   const list=rows.filter(x=>x[14]===bit);
   const a=Array.from({length:3},()=>[0,0,0]);
   for(const x of list)a[1+Math.sign(x[7]-400000)][1+Math.sign(x[8]-400000)]++;
   result[bit]=a;
 }
 return result;
}
function count(rows){
 const result={n:rows.length,bit4:0,under_mean:0,under_instant:0,both_low:0,unflagged_over:0};
 for(const x of rows){
   if(x[14]===4){
     result.bit4++;
     if(x[7]<400000)result.under_mean++;
     if(x[8]<400000)result.under_instant++;
     if(x[7]<400000&&x[8]<400000)result.both_low++;
   }else result.unflagged_over+=Number(x[7]>400000||x[8]>400000);
 }
 return result;
}
function range(x){
 const a=x.slice().sort((p,q)=>p-q),n=a.length;
 return n?[a[0],a[(n-1)>>1]+a[n>>1],a[n-1],sum(a)]:null;
}
function totals(g){
 const flat=g.flatMap(x=>x.series),signs=count(flat);
 const speeds=g.map(x=>x.rate);
 return {reports:g.length,reads:signs,display_tenths:range(speeds),sum_squares:sum(speeds.map(n=>n*n)),
   average_mW:range(flat.map(x=>x[7])),instant_mW:range(flat.map(x=>x[8])),
   sm_MHz:range(flat.map(x=>x[12])),temp_C:range(flat.map(x=>x[10]))};
}
function group(rows){
 const result={};
 for(const mem of [13801,14001]){
   const all=rows.filter(g=>g.mem===mem&&g.series.every(x=>x[13]===mem));
   const high=all.filter(g=>g.series.every(x=>x[11]>=90));
   result[mem]={matched:totals(all),high:totals(high),
     all_flagged:totals(high.filter(g=>g.series.every(x=>x[14]===4))),
     mixed:totals(high.filter(g=>g.series.some(x=>x[14]===4)&&g.series.some(x=>x[14]===0))),
     clear:totals(high.filter(g=>g.series.every(x=>x[14]===0)))};
 }
 return result;
}
function partition(rows,spans,margin){
 const drop={thin:0,step:0};const selected=[];
 let scan=0;
 for(const [l,r,rate,mem] of spans){
   // Both clocks must lie inside the eroded report interval. Each record
   // is used at most once per margin even at a wall-clock discontinuity.
   const a=l+margin*S,b=r-margin*S;
   while(scan<rows.length&&rows[scan][1]<a)scan++;
   let k=scan;const series=[];
   while(k<rows.length&&rows[k][1]<b){
      let x=rows[k++];
      if(x[3]<b&&x[15]>=a&&x[15]<b)series.push(x);
   }
   scan=k;
   if(series.length<60-2*margin-6){drop.thin++;continue;}
   if(series.some((x,i)=>i&&(x[0]!==series[i-1][0]+1||x[15]<=series[i-1][15]))){drop.step++;continue;}
   selected.push({rate,mem,series});
 }
 return {margin_s:margin,drop,kept:totals(selected),cohorts:group(selected)};
}
function analyze(rows,sessions,origin){
 ok(rows.length>0&&rows[0][4]===0);
 let steps=0,skew=0;
 for(const [j,x] of rows.entries()){
   ok(x.length===16&&x.every(Number.isSafeInteger)&&x[0]===j&&x[1]<=x[2]&&x[2]<=x[3]);
   ok(x[5]===400000&&x[6]===400000&&[0,4].includes(x[14]));
   ok(x.slice(7,10).every(n=>n>0&&n<2000000)&&x[11]>=0&&x[11]<=100);
   if(j){
     ok(x[1]>rows[j-1][3]&&x[4]>=rows[j-1][4]);
     if(x[15]<rows[j-1][15])steps++;
   }
   skew=Math.max(skew,Math.abs(x[3]-x[15]),Math.abs(x[1]-x[15]));
 }
 const spans=[];let irregular=0,no_rate=0;
 for(const {reports} of sessions){
   for(let j=1;j<reports.length;j++){
     const p=reports[j-1],q=reports[j];
     const left=Number(BigInt(p[0])*1000000000n-origin),right=Number(BigInt(q[0])*1000000000n-origin);
     ok(Number.isSafeInteger(left)&&Number.isSafeInteger(right));
     if(left<rows[0][3]||right>rows.at(-1)[1])continue;
     if(right-left!==60*S){irregular++;continue;}
     if(q[1]===null){no_rate++;continue;}
     const v=Math.round(q[1]*10);
     ok(v/10===q[1]&&v>=0&&(!spans.length||spans.at(-1)[1]<=left));
     spans.push([left,right,v,q[7]]);
   }
 }
 ok(skew<4*S);
 return {all:count(rows),intersection:cube(rows),distinct_power_values:rows.filter(x=>x[7]!==x[9]).length,
   high:count(rows.filter(x=>x[11]>=90)),backsteps:steps,skew_below_four_seconds:true,
   pairs:spans.length,irregular,no_rate,by_margin:[4,8,12,18].map(m=>partition(rows,spans,m)),
   diagnostic:true,acceptance:false,causal:false};
}
function local(dir){
 const f=name=>fs.readFileSync(path.join(dir,name));
 const rows=z.gunzipSync(f('monitor.csv.gz')).toString('ascii').trim().split(/\r?\n/);
 ok.equal(rows.shift(),fields);
 const raw=f('monitor_method.json').toString('ascii');
 const origin=BigInt(raw.match(/"utc_origin_ns"\s*:\s*(\d+)/)[1]);
 return analyze(rows.map(x=>x.split(',').map(Number)),JSON.parse(f('series.json')),origin);
}
function check(result){
 const {all,intersection:t,high,pairs,by_margin}=result;
 ok.equal(sum(t[0].flat())+sum(t[4].flat()),all.n);ok.equal(sum(t[4].flat()),all.bit4);
 ok.equal(sum(t[4][0]),all.under_mean);ok.equal(sum(t[4].map(a=>a[0])),all.under_instant);
 ok.equal(t[4][0][0],all.both_low);ok.equal(sum(t[0][2])+t[0][0][2]+t[0][1][2],all.unflagged_over);
 ok(all.n>=high.n&&all.bit4>=high.bit4);
 ok(result.diagnostic&&result.causal===false&&result.acceptance===false);
 ok.deepEqual(by_margin.map(x=>x.margin_s),[4,8,12,18]);
 for(const {margin_s,drop,kept,cohorts} of by_margin){
   ok.equal(drop.thin+drop.step+kept.reports,pairs);
   ok(sum(Object.values(cohorts).map(z=>z.matched.reports))<=kept.reports);
   for(const c of Object.values(cohorts)){
     const split=[c.all_flagged,c.mixed,c.clear];
     ok.equal(c.high.reports,sum(split.map(k=>k.reports)));
     ok.equal(c.high.sum_squares,sum(split.map(k=>k.sum_squares)));
     for(let k of Object.keys(all))ok.equal(c.high.reads[k],sum(split.map(g=>g.reads[k])));
     ok(c.high.reports<=c.matched.reports&&c.matched.reports<=kept.reports);
     ok.equal(c.all_flagged.reads.n,c.all_flagged.reads.bit4);ok.equal(c.clear.reads.bit4,0);
     for(const q of Object.values(c)){
        const n=q.reports;
        ok(q.reads.n>=n*(60-2*margin_s-6)&&q.reads.n<=n*(62-2*margin_s));
        if(n){
          const [lo,m,hi,total]=q.display_tenths;
          ok(2*lo<=m&&m<=2*hi&&lo*n<=total&&total<=hi*n&&total*total<=n*q.sum_squares);
        }else ok(q.display_tenths===null&&q.sum_squares===0);
     }
   }
 }
}
module.exports={local,analyze,check};
if(require.main===module){
 if(process.argv[2]==='--local'){
    const r=local(process.argv[3]);check(r);console.log(JSON.stringify(r));
 }else{
    const r=JSON.parse(fs.readFileSync(path.join(__dirname,'power68.json')));
    check(r);console.log('Relative power aggregate checks',r.all.n,r.pairs);
 }
}
