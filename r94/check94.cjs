'use strict';
// Independent integer-second replay of projected receipt, timer and sensor data.
const fs=require('node:fs'),z=require('node:zlib'),c=require('node:crypto'),path=require('node:path');
const ok=require('node:assert/strict'),eq=ok.deepStrictEqual;
const DAY=86400,CUT=30687,END=DAY+CUT,NS=1000000000,SPAN=14400,WARM=60;
const sha=b=>c.createHash('sha256').update(b).digest('hex');
const int=Number.isSafeInteger,nat=n=>int(n)&&n>=0;
const add=v=>v.reduce((a,b)=>a+b,0),range=n=>Array.from({length:n},(_,i)=>i);
const mnmx=v=>v.length?[Math.min(...v),Math.max(...v)]:null;
const fields=(r,k)=>eq(Object.keys(r).sort(),k.split(' ').sort());
const U=1n<<53n,goal=400000000000000n;
const threshold=s=>Number((BigInt(s)*goal+U-1n)/U);
function round(A,B){
 let a=BigInt(A),b=BigInt(B);ok(b>0n);
 let v=a/b,r=a%b;
 if(r<0n){v--;r+=b}
 return Number(2n*r>=b?v+1n:v);
}
const rate=(n,s)=>round(BigInt(n)*U,BigInt(s)*1000000n);
function exact(a,b){
 const total=a+b,smaller=Math.min(a,b),D=1n<<BigInt(total);
 let left=0n,part=1n;
 for(let j=0;j<total-smaller;j++){
   if(j>smaller)left+=part;
   part=part*BigInt(total-j)/BigInt(j+1);
 }
 const numerator=D-left;
 return {total,smaller,numerator:String(numerator),billionths:round(1000000000n*numerator,D)};
}
function stats(v){
 const weighted=[],ranges=[];
 for(const idx of [2,5,7,8,9,10]){
   const numbers=v.map(r=>r[idx]);weighted.push(add(numbers));
   if(v.length){
     let lo=Infinity,hi=-Infinity;
     for(let n of numbers){lo=Math.min(lo,n);hi=Math.max(hi,n)}
     ranges.push([lo,hi]);
   }
 }
 return {seconds:v.length,weighted,ranges};
}
function table(q){
 fields(q,'sessions instruments through_s');
 const end=q.through_s;ok(Array.isArray(q.sessions)&&q.sessions.length>=2&&Array.isArray(q.instruments)&&int(end)&&end>CUT&&end<=END);
 const rows=Array(end+1).fill(null),gap=new Uint8Array(end+1);
 const ev=[],meters=[];
 let prior=0,later=0;
 for(const [i,p] of q.sessions.entries()){
   fields(p,'version start stop events report');
   const {start:a,stop:b,events:e,report:v}=p;
   ok(nat(a)&&nat(b)&&a<b&&v.length);
   eq(p.version,i?224:223);
   if(!i)eq([a,b],[0,CUT]);else if(i===1)eq(a,CUT);else ok(a>prior);
   for(let j=prior+1;j<=Math.min(end,a);j++)gap[j]=1;
   let n=0,good=0,wrong=0,t=a,prev=null;
   const hits=[],values=[];
   for(let k=0;k<=e.length;k++){
     const stamp=k===e.length?b:e[k][0];
     ok(nat(stamp)&&t<=stamp&&stamp<=b);
     while(n<v.length&&v[n][0]===k){
       const r=v[n++],h=r[1];
       eq(r.length,11);ok(r.every((x,j)=>nat(x)||j===2&&x===null));
       ok(r[5]<130&&r[6]<=100&&r[7]<2000&&t<=h&&h<=stamp);
       if(i===0)ok(h<CUT);if(i===1)ok(h>CUT);
       eq([r[3],r[4]],[good,wrong]);
       if(prev!==null){
         ok(h>prev&&h-prev<=70);
         if(r[2]!==null)for(let s=prev+1;s<=Math.min(h,end);s++){
           ok(!gap[s]&&!rows[s]);rows[s]=r;
         }
       }
       if(h>end)later++;
       prev=h;
     }
     if(k<e.length){
       const [time,code,ms]=e[k];
       ok(e[k].length===3&&nat(code)&&code<4&&(code===3?ms===null:nat(ms)));
       if(!i)ok(time<CUT);if(i===1)ok(time>CUT);
       if(code===0){good++;hits.push(time)}
       if(code===2)wrong++;
       if(code===0||code===2)values.push([time,good,wrong]);
       if(time<=end)ev.push([time,code,ms,Number(code===0&&good<=v.at(-1)[3])]);
     }
     t=stamp;
   }
   eq(n,v.length);meters.push({a,b,hits,values});prior=b;
 }
 const p=q.sessions.at(-1);eq(later,1);ok(p.report.at(-1)[1]===prior&&p.report.at(-1)[0]===p.events.length);
 function window(a,b){
    ok(a>=0&&a<b&&b<=end);
    const span=b-a,counts=[0,0,0,0],v=[],lags=[];
    let off=0,firm=0;
    for(let i=a+1;i<=b;i++){if(rows[i])v.push(rows[i]);off+=gap[i]}
    for(const [t,k,m,f] of ev){
      if(t<=a||t>b)continue;
      counts[k]++;firm+=f;if(k===0&&m!==null)lags.push(m);
    }
    lags.sort((x,y)=>x-y);
    return {span,counts,firm,required:threshold(span),micro_THS:rate(firm,span),gap:off,unpaired:span-v.length-off,
       display:stats(v),latency:{n:lags.length,total:add(lags),p50_p95_max_ms:lags.length?
         [.5,.95,1].map(x=>lags[Math.ceil(x*lags.length)-1]):[]}};
 }
 function match(){
    const x=[],y=[],sign=[0,0,0],map=new Map();
    for(let i=1;i<=end-DAY;i++){
       const a=rows[i],b=rows[i+DAY];if(!a||!b)continue;
       x.push(a);y.push(b);sign[1+Math.sign(b[2]-a[2])]++;
       const key=[a[8],b[8]].join(',');
       if(!map.has(key))map.set(key,[a[8],b[8],0]);
       map.get(key)[2]++;
    }
    const pairs=Array.from(map.values()).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
    return {before:stats(x),after:stats(y),delta_sign_s:sign,memory_pairs:pairs};
 }
 return {window,match,end,meters};
}
function decompose({window,match,end}){
 const d={head:window(0,CUT)},hours=[],sensitivity={};
 let paired_display=null,difference=null,earlier_matched=null;
 if(end>=DAY){d.shared=window(CUT,DAY);d.resumed=window(0,DAY)}
 if(end>DAY){
   const n=end-DAY;
   paired_display=match();earlier_matched=window(0,n);
   d.tail=window(DAY,end);
   for(let l=0;l<n;l+=3600){let h=Math.min(n,l+3600);hours.push([window(l,h),window(DAY+l,DAY+h)])}
   const a=earlier_matched.firm,b=d.tail.firm;
   difference={extra:b-a,difference_micro_THS:rate(b-a,n),day_effect_micro_THS:end===END?rate(b-a,DAY):null,conditional:exact(a,b)};
 }
 if(end===END){
    d.updated=window(CUT,END);
    eq(d.updated.firm-d.resumed.firm,difference.extra);eq(d.head,earlier_matched);
 }
 for(let [k,w] of Object.entries(d))if(w.span>=3600)
   sensitivity[k]=[-10,-5,-2,0,2,5,10].map(t=>[t,rate(w.firm,w.span+t)]);
 return {end_s:end,windows:d,shared_s:DAY-CUT,paired_display,hours,earlier_matched,sensitivity,
    difference,independent_settlement:null,manual_frequency_intervention:false,proof_of_improvement:false,seconds_per_day:DAY};
}
function driver(q){
 fields(q,'phase_ns seconds power status');
 const {seconds:s,phase_ns:f,power:v}=q;
 ok(int(s)&&s>=30&&s<=SPAN&&int(f)&&Math.abs(f)<=NS/2);
 eq([v[0][0],v.at(-1)[0]],[-4,s+4]);
 const w=v.filter(r=>r[0]>=0&&r[0]<=s),a=w[0],b=w.at(-1);
 eq([a[0],b[0]],[0,s]);
 const anchor=Math.floor(a[1]/NS)*NS;
 for(let [i,r] of v.entries()){
   ok(r.length===16&&r.every(int));
   const [j,t,p,u,e,x,y,A,B,C,h,g,l,m,k]=r;
   ok(0<t&&t<=p&&p<=u&&e>=0&&x===400000&&y===400000&&k>=0);
   ok(h>=0&&h<130&&g>=0&&g<=100&&[A,B,C,l,m].every(t=>t>0&&t<2e6));
   if(i)ok(j>v[i-1][0]&&t>v[i-1][3]&&e>=v[i-1][4]);
   ok(t-anchor>=j*NS&&t-anchor<(j+1)*NS);
 }
 const diffs=w.slice(1).map((x,i)=>x[15]-w[i][15]);
 const delta=b[4]-a[4],width=[b[1]-a[2],b[2]-a[1]],e=BigInt(delta)*1000000000000n;
 ok(width[0]>0&&delta>0);
 const meter=[Number(e/BigInt(width[1])),1+Number((e-1n)/BigInt(width[0]))];
 let wall_micro_W=null;
 function sides(t){
    const left=v.findLastIndex(y=>y[15]<=t),right=v.findIndex(y=>y[15]>t);
    return left>=0&&right===left+1&&right+1<v.length?[v[left][4],v[right+1][4]]:null;
 }
 const init=sides(WARM*NS),last=sides((WARM+s)*NS);
 if(init&&last){
   ok(init[1]<=last[0]);
   wall_micro_W=[Math.floor((last[0]-init[1])*1000/s),Math.ceil((last[1]-init[0])*1000/s)];
 }
 const col=j=>w.map(r=>r[j]),triple=j=>[...mnmx(col(j)),add(col(j))];
 const d=new Map();
 for(const k of col(14))d.set(k,(d.get(k)||0)+1);
 return {samples:w.length,lost:s+1-w.length,limit_mW:400000,energy_mJ:delta,elapsed_ns:width,
    monotone_micro_W:meter,wall_micro_W,wall_step_ns:mnmx(diffs),wall_backwards:diffs.filter(t=>t<0).length,
    drift_ns:mnmx(w.map(r=>r[15]-r[3]+anchor-WARM*NS-f)),offset_ns:[a[15]-WARM*NS,b[15]-(WARM+s)*NS],phase_ns:f,
    max_gap_ns:Math.max(...w.slice(1).map((r,i)=>r[2]-w[i][1])),max_read_ns:Math.max(...w.map(r=>r[3]-r[1])),
    average_mW:triple(7),instant_mW:triple(8),temp:triple(10),util:triple(11),core:triple(12),mem:triple(13),
    average_over:col(7).filter(t=>t>400000).length,instant_over:col(8).filter(t=>t>400000).length,
    reasons:[...d.entries()].sort((x,y)=>x[0]-y[0])};
}
function status(q,meter,offset){
 const v=q.status;
 const c={rows:v.length,read:0,online:0,reset:0,failed:0,unassigned:0,same_s:0,by_finish:0,conflict:0,last_missing:0};
 const times=[],rates=[],fee=[],mem=[],lags=[],ups=[];
 for(let [i,row] of v.entries()){
   eq(row.length,17);
   const [n,t,d,code,up,x,y,hps,fees,,temp,util,,clk,,online,last]=row;
   ok(row.slice(0,4).every(nat)&&t>WARM*NS&&t<=(WARM+q.seconds)*NS&&d<60*NS&&code<=2);
   if(i)ok(n>v[i-1][0]&&t>v[i-1][1]);
   if(!code){ok(row.slice(4).every(v=>v===null));c.failed++;continue}
   ok(row.slice(4,-1).every(nat)&&temp<130&&util<=100&&online<=1&&(last===null||int(last)));
   c.read++;c.online+=online;if(code===2)c.reset++;
   times.push(d);mem.push(clk);fee.push(fees);rates.push(hps);
   const lo=offset+Math.floor(t/NS),hi=offset+Math.floor((t+d+1e6)/NS);
   const which=meter.filter(({a,b})=>a<=lo&&lo<=b);
   if(which.length!==1){c.unassigned++;continue}
   const {a,hits,values}=which[0];ups.push(lo-a-up);
   const first=x+y?values[x+y-1]:[a,0,0],next=values[x+y];
   if(!first||first[1]!==x||first[2]!==y||next?.[0]<lo||first[0]>hi)c.conflict++;
   else if(first[0]<=lo)c.same_s++;
   else c.by_finish++;
   if(x&&hits[x-1]!==undefined&&last!==null)lags.push(last+offset-hits[x-1]);else c.last_missing++;
 }
 return {...c,uptime_s:mnmx(ups),latest_lag_s:mnmx(lags),last_exact:lags.filter(v=>v===0).length,observed_fee_bp:mnmx(fee),
      memory:mnmx(mem),duration_ns:mnmx(times),mean_hps:rates.length?round(rates.reduce((s,v)=>s+BigInt(v),0n),rates.length):null,rate_hps:mnmx(rates)};
}
function instruments(q,model){
 if(!q.instruments.length)return null;
 eq(q.instruments.length,2);ok(q.through_s>DAY+WARM);
 const arms=q.instruments.map((x,i)=>{
   const offset=i*DAY,t=offset+WARM,seconds=Math.min(SPAN,q.through_s-t);
   eq(x.seconds,seconds);return {seconds,power:driver(x),local:status(x,model.meters,offset),production:model.window(t,t+seconds)};
 });
 return {start_s:WARM,arms,matching_length:arms[0].seconds===arms[1].seconds,continuous_power_day:false};
}
function aggregate(q){
 const model=table(q);
 return {...decompose(model),instruments:instruments(q,model)};
}
function summary(d){
 eq(d.seconds_per_day,DAY);eq(d.shared_s,DAY-CUT);
 ok(d.independent_settlement===null&&d.proof_of_improvement===false&&d.manual_frequency_intervention===false);
 function check(w){
    const {span:n,counts,firm:x,display:v,gap,unpaired,latency}=w;
    eq(counts.length,4);ok(counts.every(nat)&&nat(x)&&x<=counts[0]&&nat(gap)&&nat(unpaired));
    eq([w.micro_THS,w.required],[rate(x,n),threshold(n)]);
    eq(v.seconds+gap+unpaired,n);ok(nat(v.seconds)&&nat(latency.n)&&nat(latency.total));eq(latency.n,counts[0]);
    const lat=latency.p50_p95_max_ms;
    if(!latency.n){eq(lat,[]);eq(latency.total,0)}else{
       eq(lat.length,3);ok(lat.every(nat)&&lat[0]<=lat[1]&&lat[1]<=lat[2]&&lat[2]<=latency.total&&latency.total<=lat[2]*latency.n);
    }
    eq(v.weighted.length,6);eq(v.ranges.length,v.seconds?6:0);
    for(const [i,y] of v.weighted.entries()){
       if(!v.seconds)eq(y,0);else ok(v.ranges[i][0]*v.seconds<=y&&v.ranges[i][1]*v.seconds>=y);
    }
 }
 function equals(w,parts){
    for(const k of ['firm','span','gap','unpaired'])eq(w[k],add(parts.map(v=>v[k])));
    for(let i of range(4))eq(w.counts[i],add(parts.map(v=>v.counts[i])));
    for(let i of range(6))eq(w.display.weighted[i],add(parts.map(v=>v.display.weighted[i])));
    for(const k of ['n','total'])eq(w.latency[k],add(parts.map(v=>v.latency[k])));
 }
 const w=d.windows;
 for(const [k,m] of Object.entries(w)){
    check(m);
    if(m.span>=3600)eq(d.sensitivity[k],[-10,-5,-2,0,2,5,10].map(x=>[x,rate(m.firm,m.span+x)]));
 }
 eq(w.head.span,CUT);
 if(w.resumed){eq(w.resumed.span,DAY);equals(w.resumed,[w.head,w.shared])}
 if(d.end_s>DAY){
    const a=d.earlier_matched,b=w.tail,s=d.end_s-DAY;
    eq(a.span,s);eq(b.span,s);
    eq(d.hours.length,Math.ceil(s/3600));
    for(const [j,v] of d.hours.entries()){eq(v.length,2);v.forEach(check);eq(v[0].span,v[1].span);eq(v[1].span,Math.min(s-j*3600,3600))}
    equals(a,d.hours.map(x=>x[0]));equals(b,d.hours.map(x=>x[1]));
    eq(d.difference.conditional,exact(a.firm,b.firm));
    eq(d.difference.extra,b.firm-a.firm);eq(d.difference.difference_micro_THS,rate(b.firm-a.firm,s));
    const m=d.paired_display;
    eq(m.before.seconds,m.after.seconds);eq(m.before.seconds,add(m.delta_sign_s));
    eq(m.before.seconds,add(m.memory_pairs.map(v=>v[2])));
    eq(m.delta_sign_s.length,3);ok(m.delta_sign_s.every(nat));
    for(let i of [0,1])eq([m.before,m.after][i].weighted[3],add(m.memory_pairs.map(v=>v[i]*v[2])));
    ok(m.before.seconds<=Math.min(a.display.seconds,b.display.seconds));
    if(d.end_s===END){
       eq(w.updated.span,DAY);eq(w.head,a);equals(w.updated,[w.shared,w.tail]);
       eq(d.difference.day_effect_micro_THS,rate(w.updated.firm-w.resumed.firm,DAY));
    }else eq(d.difference.day_effect_micro_THS,null);
 }
 if(d.instruments){
    eq(d.instruments.start_s,WARM);eq(d.instruments.continuous_power_day,false);eq(d.instruments.arms.length,2);
    const lens=d.instruments.arms.map(v=>v.seconds);
    eq(lens,[SPAN,Math.min(SPAN,d.end_s-DAY-WARM)]);eq(d.instruments.matching_length,lens[0]===lens[1]);
    for(const {seconds:s,power:p,local:a,production:v} of d.instruments.arms){
       check(v);eq(v.span,s);eq(s+1,p.samples+p.lost);eq(p.limit_mW,400000);
       const [l,u]=p.elapsed_ns,e=BigInt(p.energy_mJ)*1000000000000n;
       ok(l>0&&u>=l&&e>0n);
       eq(p.monotone_micro_W,[Number(e/BigInt(u)),Number((e+BigInt(l)-1n)/BigInt(l))]);
       eq(a.read+a.failed,a.rows);eq(a.read,a.unassigned+a.same_s+a.by_finish+a.conflict);
    }
 }
}
function readout(b){const q=JSON.parse(z.gunzipSync(b));return {...aggregate(q),projection_sha256:sha(b)}}
if(require.main===module){
 const args=process.argv.slice(2);
 if(args[0]==='--pipe'&&args.length===1){
    const [q,expected]=JSON.parse(fs.readFileSync(0,'utf8'));
    const v=aggregate(q);eq(v,expected);summary(v);
    console.log('R94 checked',v.end_s,'seconds. Local comparison only.');
 }else{
    const doc=JSON.parse(fs.readFileSync(path.join(__dirname,'aggregate94.json')));
    if(args.length){eq(args[0],'--records');eq(args.length,2);eq(readout(fs.readFileSync(args[1])),doc)}
    summary(doc);eq(doc.end_s,END);eq(doc.instruments.matching_length,true);ok(/^[a-f0-9]{64}$/.test(doc.projection_sha256));
    console.log('R94',doc.windows.resumed.firm,doc.windows.updated.firm,'change',doc.difference.extra);
 }
}
module.exports={table,driver,status,aggregate,summary,exact,readout};
