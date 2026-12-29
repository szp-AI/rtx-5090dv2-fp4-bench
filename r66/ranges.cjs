'use strict';
// Independent descending stack for exact bounds, monotone cursors for fixed lengths.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const z=require('node:zlib'),crypto=require('node:crypto');
const {allWidths}=require('./window.cjs');
const unit=70093866270720n,target=3352n,NS=1e9,MS=1e9,PS=1e12;
const nat=x=>Number.isSafeInteger(x)&&x>=0;
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const read=(dir,file)=>fs.readFileSync(path.join(dir,file));
const asJson=b=>JSON.parse(b.toString('ascii'));
const divup=(a,b)=>Number((a+b-1n)/b);
const rate=(n,t)=>Number(BigInt(n)*unit)/t;
function intervalBound(lower,upper){
 const stack=[];let k=0;
 for(let i=0;i<upper.length;i++){
    assert(nat(lower[i])&&nat(upper[i])&&lower[i]<=upper[i]);
    assert(!i||lower[i]>=lower[i-1]&&upper[i]>=upper[i-1]);
    const room=BigInt(upper[i])*target-BigInt(i)*unit;
    if(!stack.length||room>stack.at(-1)[0])stack.push([room,i]);
 }
 for(let j=lower.length-1;j>=0&&stack.length;j--){
    const need=BigInt(lower[j])*target-BigInt(j+1)*unit;
    while(stack.length&&stack.at(-1)[0]>=need){
       const i=stack.pop()[1];k=Math.max(k,j+1-i);
    }
 }
 assert(k>0);
 return {most_credited_launches:k,maximum_goal_ns:divup(BigInt(k)*unit,target*1000n)};
}
function count(lower,upper,width){
 let left=0,n=0;
 for(let j=0;j<lower.length;j++){
    while(lower[j]>upper[left]+width)left++;
    n=Math.max(n,j-left+1);
 }
 return n;
}
function bands(data,x){
 const n=data.length,T=x.elapsed_ns*1000;
 assert(n%16===0&&n<=172160&&n>0&&nat(T)&&T>0&&T<=1900*PS);
 assert.equal(x.shots,n);assert.equal(x.ms_quantization,1);assert.equal(x.absolute_limit_claim,false);
 assert(['pilot','duration'].includes(x.mode));assert(x.mode==='pilot'?n<=4096:T>=1800*PS);
 const r=[],d=[],lo=[],hi=[],k=[],parts=Array.from({length:Math.ceil(T/(60*PS))},(_,j)=>[Math.min(60*PS,T-j*60*PS)/1000,0,0]);
 let old=0,sum=0,min=Infinity,max=0;
 for(let j=0;j<n;j++){
    const v=data[j];assert.equal(v.length,4);assert(v.every(nat));
    const [delta,rec,sig,ev]=v;
    const b=old+delta*MS;old=b;
    assert(b+rec*MS<=T+MS&&b+sig*MS<=T&&sig+1>=rec&&rec>0&&ev>0&&ev<NS);
    r.push(b);d.push(Math.min(T,b+rec*MS));lo.push(b+sig*MS);hi.push(Math.min(T,b+(sig+1)*MS));
    if(j>=3)assert(d[j-3]<=r[j]+MS);
    if(j>=6)assert(lo[j-6]<=r[j]);
    const part=parts[Math.min(parts.length-1,Math.floor(lo[j]/(60*PS)))];part[1]++;part[2]+=ev;
    k.push(ev);sum+=ev;min=Math.min(min,ev);max=Math.max(max,ev);
 }
 assert.equal(x.ops,String(unit*BigInt(n)));assert.equal(x.words,n*510*128*64);
 assert.equal(x.event_ns,sum);assert.equal(x.full_TOPS,rate(n,T));assert.equal(x.event_TOPS,rate(n,1000*sum));
 assert.equal(x.required,divup(target*BigInt(T),unit));
 assert.equal(x.hits_rate,BigInt(n)*unit>=BigInt(T)*target);
 assert.equal(x.fastest_ns,min);assert.equal(x.slowest_ns,max);
 assert.deepEqual(x.minute_floor,parts);
 assert.deepEqual(x.host_bound,intervalBound(r,d));
 assert.deepEqual(x.signed_bound,intervalBound(lo,hi));
 const sens=[];let prefix;
 for(const ppm of [0,1000,50000,100000,200000,300000]){
    const p=[0];
    for(const t of k){
       const low=ppm?Math.max(0,Math.floor(t*(1000000-ppm)/1000)-2000000):1000*t;
       p.push(p.at(-1)+low);
    }
    const ps=p.at(-1);assert(nat(ps));
    const m=allWidths(p);
    if(ppm===1000){prefix=p;assert.deepEqual(x.service_bound,m)}
    sens.push({ppm,subtract_ns:ppm===0?0:2000,ps,tops:ps?rate(n,ps):null,...m});
 }
 assert.deepEqual(x.sensitivity,sens);
 // Latest feasible start scheduling in the widened host envelopes.
 let end=T+MS;
 for(let i=n-1;i>=0;i--){
    end=Math.min(end,d[i]+MS)-(prefix[i+1]-prefix[i]);
    assert(end>=Math.max(0,r[i]-MS));
 }
 const pre=prefix.slice(0,n),post=prefix.slice(1),widths=[];
 for(const width_ms of [50,100,125,150,200,250,500,1000,5000,10000,30000,60000,300000,600000,1800000]){
    const w=width_ms*MS;if(w>T)break;
    const host=count(r,d,w),signed=count(lo,hi,w),service=count(pre,post,w);
    widths.push({width_ms,host,signed,service,host_TOPS:rate(host,w),signed_TOPS:rate(signed,w),
       service_TOPS:rate(service,w),below_goal:[host,signed,service].map(j=>BigInt(j)*unit<target*BigInt(w))});
 }
 assert.deepEqual(widths,x.widths);
 return {n,host:x.host_bound,service:x.service_bound,signed:x.signed_bound,verified:widths.length};
}
function clockReadings(packet){
 const {version,times,values}=packet;
 assert.equal(version,'clock-field-bracket/1');
 assert.deepEqual(Object.keys(packet).sort(),['times','values','version']);
 assert.equal(times.length,4);
 assert(times.every(row=>row.length===2));
 const line=times.flat();
 assert(line.every((n,i)=>Number.isSafeInteger(n)&&n>=(line[i-1]??0)));
 assert.deepEqual(Object.keys(values).sort(),['sw_power','sw_thermal']);
 const summary={};
 for(const [name,f] of Object.entries(values)){
   assert(f.rc.length===4&&f.types.length===4&&f.rc.every(x=>Number.isSafeInteger(x)&&x>=0)&&
          f.types.every(x=>x===null||(Number.isSafeInteger(x)&&x>=0)));
   if(!('ns' in f)){
      assert.deepEqual(Object.keys(f).sort(),['rc','types']);summary[name]={status:'unavailable'};continue;
   }
   assert.deepEqual(Object.keys(f).sort(),['ns','rc','types','us']);
   assert(f.rc.every(x=>x===0)&&f.types.every(v=>v===3||v===4));
   const {ns,us}=f;
   assert([ns,us].every(a=>a.length===4&&a.every(Number.isSafeInteger)&&a[0]===0));
   let valid=true,worst=0n;
   for(const [i,j] of [[0,1],[0,2],[0,3],[1,2],[1,3],[2,3]]){
     const d=BigInt(ns[j])-BigInt(ns[i]);
     const u=1000n*(BigInt(us[j])-BigInt(us[i]));
     valid=valid&&d>=0n&&u>=0n&&d<=u+1000000n;
     const earlier=BigInt(times[j][0])-BigInt(times[i][1])-u;
     const later=u-(BigInt(times[j][1])-BigInt(times[i][0]));
     if(earlier>worst)worst=earlier;
     if(later>worst)worst=later;
   }
   summary[name]=valid&&worst<=1000000n?
      {status:'reported',outer_ns:ns[3],inner_ns:ns[2]-ns[1],outer_us:us[3],
       inner_us:us[2]-us[1],max_interval_residual_ns:Number(worst)}:{status:'inconsistent'};
 }
 return summary;
}
function validReaders(m){
 const obs=m.paired_queries,r=m.spacing;
 assert(r.continuous===true&&obs.both_missing===0);
 const masks=Array(obs.reads).fill(3);
 let total=0,old=-1;
 for(const line of r.exceptions){
   const [j,mask,delay,dt]=line;
   assert(line.length===4&&line.every(Number.isSafeInteger));
   assert(old<j&&j<masks.length&&(mask===1||mask===2)&&dt>0&&dt<=obs.max_ns&&dt<250000000);
   assert(mask===2?delay>=90000000&&delay<dt:delay===0);
   masks[j]=mask;old=j;total+=delay;
 }
 assert(masks.every((v,i)=>v&(i===0?3:masks[i-1])));
 assert.equal(total,r.delayed_ns);assert.equal(masks.filter(x=>x===2).length,obs.first_missing);
 assert.equal(masks.filter(x=>x===1).length,obs.second_missing);
}
function checkCounters(m,x){
 if(m.spacing||x.mode==='duration')validReaders(m);
 assert([m.interior,m.software_flag,m.flagged_lower].every(v=>Number.isSafeInteger(v)&&v>=0));
 assert(m.flagged_lower<=m.software_flag&&m.software_flag<=m.interior&&m.interior<m.samples);
 const c=m.clocks;
 if(!c){assert.equal(x.mode,'pilot');return;}
 assert.deepEqual(clockReadings(c.record),c.reported);
 const [a,b,d,e]=c.record.times;
 assert.equal(c.outer_extra_ns,e[1]-a[0]-x.elapsed_ns);
 assert.equal(c.inner_excluded_ns,x.elapsed_ns-(d[0]-b[1]));
 assert(c.outer_extra_ns>=0&&c.inner_excluded_ns>=0);
}
function meterRows(rows){
 const result=[];let t=0;
 for(const r of rows){
    assert.equal(r.length,13);
    assert(r.every(n=>Number.isSafeInteger(n)&&n>=0));
    const [dt,a,b,c,mw,delta_mJ,C,clock,util,flags,retry_bad,limit,enforced]=r;
    t+=dt;
    const s={start_ns:t,e0_ns:t+a,e1_ns:t+a+b,sample_ns:t+a+b+c,W:mw/1000,delta_mJ,C,clock,
             util,flags,retry_bad,limit,enforced};
    assert(t>(result.at(-1)?.sample_ns??0)&&delta_mJ>=(result.at(-1)?.delta_mJ??0));
    assert(clock<=10000&&util<=100&&C<63&&!(flags&232)&&limit===400&&enforced===400);
    result.push(s);
 }
 assert.equal(result[0].delta_mJ,0);
 return result;
}
function energyCalc(values,t0,t1,first,final){
 const moduleDir=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r64'))?'../r64':'../release/r64');
 const {compare}=require(path.join(moduleDir,'power_interval.cjs'));
 const outer=compare(values,t0,t1),bracket=values.slice(first,final+1);
 const active=values.filter(r=>r.start_ns>=t0&&r.sample_ns<=t1);
 assert.deepEqual(bracket.slice(1),active);
 const both=v=>v.W<400&&!!(v.flags&4),flag=v=>v.flags&4;
 const span=v=>v.length?[Math.min(...v),Math.max(...v)]:null;
 const mins=[];
 for(let left=t0;left<t1;left+=60*NS){
    const right=Math.min(t1,left+60*NS),group=active.filter(x=>x.start_ns>=left&&x.start_ns<right);
    const energy=right-left===60*NS?compare(values,left,right).wall_uW_if_monotone:null;
    mins.push({length_ns:right-left,n:group.length,flagged:group.filter(flag).length,flagged_lower:group.filter(both).length,
         temperature_C:span(group.map(x=>x.C)),clock_MHz:span(group.map(x=>x.clock)),
         mW:span(group.map(x=>Math.round(x.W*1000))),uW_if_monotone:energy});
 }
 let lag=t1-bracket.at(-1).start_ns,flat=0,pad=0;
 for(let i=0;i<bracket.length;i++){
   if(i)lag=Math.max(lag,bracket[i].sample_ns-bracket[i-1].start_ns);
   if(i+1===bracket.length||bracket[i].delta_mJ!==bracket[i+1].delta_mJ){
      let j=i;
      while(j>0&&bracket[j-1].delta_mJ===bracket[i].delta_mJ)j--;
      flat=Math.max(flat,bracket[i].e1_ns-bracket[j].e0_ns);
      pad=Math.max(pad,bracket[Math.min(i+1,bracket.length-1)].e1_ns-bracket[Math.max(0,j-1)].e0_ns);
   }
 }
 const lo=bracket[0],hi=bracket.at(-1);
 return {minutes:mins,derived:{outer,energy_mJ:hi.delta_mJ-lo.delta_mJ,
    energy_span_twice_ns:hi.e0_ns-lo.e0_ns+hi.e1_ns-lo.e1_ns,peak_C:Math.max(...bracket.map(v=>v.C)),
    lowest_C:Math.min(...bracket.map(v=>v.C)),min_W:Math.min(...bracket.map(v=>v.W)),max_W:Math.max(...bracket.map(v=>v.W)),
    over_400:bracket.filter(v=>v.W>400).length,inner_clock_MHz:span(bracket.slice(1,-1).map(v=>v.clock)),
    rechecks:values.filter(v=>v.retry_bad).length,interior:active.length,samples:bracket.length,
    software_flag:active.filter(flag).length,flagged_lower:active.filter(both).length,max_sample_gap_ns:lag,
    equal_mJ_span_ns:flat,equal_mJ_padded_ns:pad}};
}
function energyFiles(dir,m,score){
 const {pieces,first,final,start,end,minutes}=asJson(read(dir,'energy.json'));
 assert.equal(end-start,score.elapsed_ns);assert(pieces.length>0&&pieces.length<=32);
 let rows=[];
 for(const [i,item] of pieces.entries()){
    assert.equal(item.name,'meter'+String(i).padStart(2,'0')+'.json.gz');assert.equal(rows.length,i*2048);
    const b=read(dir,item.name);assert.equal(sha(b),item.sha256);
    const raw=z.gunzipSync(b),v=asJson(raw);
    assert.equal(JSON.stringify(v),raw.toString('ascii'));assert(v.length<=2048&&v.length);
    rows.push(...v);
 }
 const values=meterRows(rows);
 const result=energyCalc(values,start,end,first,final);
 assert.deepEqual(result.minutes,minutes);
 assert.deepEqual(minutes.map(z=>z.length_ns),score.minute_floor.map(z=>z[0]));
 for(const [k,val] of Object.entries(result.derived))assert.deepEqual(m[k],val,k);
 if(m.paired_queries)assert.equal(m.paired_queries.reads,values.length+m.rechecks);
 if(m.clocks){
   const [a,b,c,d]=m.clocks.record.times;
   assert(values[first].sample_ns<=a[0]&&a[1]<=start&&start<=b[0]&&b[1]<=values[first+1].start_ns);
   assert(values[final].sample_ns<=c[0]&&c[1]<=end&&end<=d[0]&&d[1]<=values[final+1].start_ns);
 }
}
function check(dir){
 const {chunks,calculated}=asJson(read(dir,'ceilings.json'));
 const rows=[];
 assert(chunks.length>0&&chunks.length<=22);
 for(const [i,{name,sha256}] of chunks.entries()){
   assert.equal(name,'bands'+String(i).padStart(2,'0')+'.json.gz');assert.equal(rows.length,i*8192);
   const b=read(dir,name);assert.equal(sha(b),sha256);
   const raw=z.gunzipSync(b),list=asJson(raw);
   assert.equal(JSON.stringify(list),raw.toString('ascii'));assert(list.length>0&&list.length<=8192);
   rows.push(...list);
 }
 const result=bands(rows,calculated);
 const q=asJson(read(dir,'summary.json'));
 assert.equal(q.mode,calculated.mode);assert.equal(q.receipts.checked_words,calculated.words);
 assert.deepEqual(q.receipts,{checked_words:calculated.shots*4177920,controls_separate:true,
    matched_batches:calculated.shots/16,matched_shot_pairs:calculated.shots,precommitted:172160,
    unique_inputs:calculated.shots,unique_outputs:calculated.shots});
 assert.equal(q.control_words,41779200);
 assert.equal(q.device_logs_certified,false);
 const m=q.monitor;
 assert.equal(m.reported_limit_W,400);assert(m.peak_C<63&&m.min_W>0&&m.max_W>=m.min_W);
 assert.equal(m.checkpoints,27+result.n);
 assert.equal(m.bracket_W,m.energy_mJ*2000000/m.energy_span_twice_ns);
 assert.equal(m.guards_observed,m.max_sample_gap_ns<=NS&&m.equal_mJ_padded_ns<60*NS);
 assert.equal(m.outer.wall_ns,calculated.elapsed_ns);
 checkCounters(m,calculated);
 energyFiles(dir,m,calculated);
 return result;
}
module.exports={intervalBound,count,check,bands,clockReadings,checkCounters,meterRows,energyCalc};
if(require.main===module)console.log(JSON.stringify(check(process.argv[2]||__dirname)));
