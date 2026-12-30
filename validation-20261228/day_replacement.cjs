'use strict';
// Independent event order solution. No network, hardware or miner access.
const fs=require('node:fs'),P=require('node:path'),a=require('node:assert/strict'),hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const here=fs.existsSync(P.join(__dirname,'prl_source.cjs'))?__dirname:P.join(__dirname,'../public');
const S=require(P.join(here,'prl_source.cjs'));
const D=86400,unit=1n<<53n,H=1000000000000n,goal=3837;
const widths=[600,1800,3600,7200,21600,43200,64800,86400],caps=[400,401,450,500],names=['fixed','recovery','version','last'];
const file=P.join(__dirname,'day_replacement.json');
const up=(x,y)=>Number((x+y-1n)/y);
const json=f=>JSON.parse(fs.readFileSync(f));
function envelope(t,d){
  // Maximum width containing no more than j original events.
  a(t.every((x,i)=>x>0&&x<=d&&(!i||x>=t[i-1])));
  const v=[0,...t,d+1],max=[];
  for(let count=0;count<=t.length;count++){
    const shift=count+1;let ans=0;
    for(let j=shift;j<v.length;j++)ans=Math.max(ans,v[j]-v[j-shift]-1);
    max.push(ans);
  }
  a.equal(max.at(-1),d);
  return max
}
function capBlock(max,missing,C,U){
  if(missing<=0)return [0,null,0];
  function best(w){
    let k=0;
    for(let m=0;m<max.length;m++)k=Math.max(k,Number(BigInt(Math.min(w,max[m]))*C/U)-m);
    return k
  }
  for(let m=0;m<max.length;m++){
     const w=up(BigInt(missing+m)*U,C);
     if(w<=max[m])return [w,best(w-1),best(w)];
  }
  return [null,best(max.at(-1)),null]
}
function tail(rate,missing,c){
  // Every entry in this data is below the smallest ceiling or is a
  // full-goal allowance for missing time, so all increments are nonnegative.
  if(!missing)return [0,null,0];
  const prefix=new Float64Array(rate.length+1);
  for(let i=0;i<rate.length;i++){a(rate[i]<=c);prefix[i+1]=prefix[i]+c-rate[i]}
  const best=w=>{
    let r=0;for(let j=w;j<prefix.length;j++)r=Math.max(r,prefix[j]-prefix[j-w]);return r
  }
  let lo=0,hi=rate.length;
  if(best(hi)<missing)return [null,best(hi),null];
  while(hi>lo+1){const mid=(lo+hi)>>1;if(best(mid)<missing)lo=mid;else hi=mid}
  return [hi,best(lo),best(hi)]
}
function measure(raw,start){
 const t=[],end=start+D,versions=new Set();
 let left=0,right=0,small=0,large=0,coverage=0,inside=0,accepted=0,stale=0,invalid=0,area_tenths=0,meter_seconds=0;
 const rates=new Int32Array(D).fill(4000);
 for(const p of raw.parts){
    if(!p.jobs.length){
        a.deepEqual(p,{first:p.first,last:p.first,version:null,reports:[],outcomes:[],jobs:[]});
        continue;
    }
    const over=Math.min(p.last,end)-Math.max(p.first,start);
    if(over>0){inside+=over;versions.add(p.version||'unreported')}
    let count=0;
    for(const [at,k] of p.outcomes){
        if(k==='ok')count++;
        if(at<=start||at>end)continue;
        if(k==='ok'){accepted++;if(count<=p.reports.at(-1)[2])t.push(at-start)}
        if(k==='stale')stale++;
        if(k==='invalid')invalid++;
    }
    const v=p.reports;
    for(let j=1;j<v.length;j++){
       const [s,x]=v[j-1],[e,y]=v[j];
       if(y===null||s>=end||e<=start)continue;
       for(let u=Math.max(s,start);u<Math.min(end,e);u++){
          meter_seconds++;area_tenths+=y;
          if(x===null)continue;
          coverage++;left+=x;right+=y;small+=Math.min(x,y);large+=Math.max(x,y);
          rates[u-start]=Math.max(x,y)+1
       }
    }
 }
 const m=envelope(t,D),counts=widths.map(w=>m.findIndex(n=>n>=w));
 const display=widths.map(w=>{
    let val=0;for(let j=0;j<w;j++)val+=rates[j];let low=val;
    for(let j=w;j<D;j++){val+=rates[j]-rates[j-w];if(val<low)low=val}
    return low
 });
 const trials=caps.map(c=>[capBlock(m,goal-t.length,BigInt(c)*H,unit),tail(rates,Math.max(0,4000*D-display.at(-1)),10*c)]);
 return {versions:[...versions].sort(),accepted,confirmed:t.length,stale,invalid,session_gap_s:D-inside,
       unpaired_s:inside-meter_seconds,meter_seconds,area_tenths,both:[coverage,left,right,small,large],counts,display,caps:trials}
}
function rebuild(root,folder){
 const early=P.join(root,'histextra.json.gz');
 const base=S.src(fs.existsSync(early)?early:P.join(root,'mining.json.gz'));
 S.checked(base,base.binding.epoch);
 const measures={fixed:measure(base,S.plan.fixed)};
 if(folder){
   const read=k=>fs.readFileSync(P.join(folder,k));
   const d=JSON.parse(read('plan.json')),mark=JSON.parse(read('endpoint.json')).utc;
   a.equal(hash(read('plan.json')),'a99adf8b19ff71c21eaccf5d884811c61c65e0963dfa1c241ba728f1e0a94f72');
   const ns=fs.readFileSync(P.join(root,'follow/meter/method.json'),'utf8').match(/"utc_origin_ns"\s*:\s*(\d+)/);
   const origin=up(BigInt(ns[1]),1000000000n)+5;
   const reference=base.binding.epoch+base.parts.filter(p=>p.first<=origin-base.binding.epoch-D).at(-1).first;
   const data=S.src(P.join(folder,'mining.json.gz'));
   const end=reference+data.parts.at(-1).reports.at(-1)[0];
   a(mark<=end&&end<=mark+96);
   const starts=[origin,d.epoch,d.until-D];
   for(const [i,t]of starts.entries())if(t+D<=mark)measures[names[1+i]]=measure(data,t-reference);
 }
 return measures
}
function verify(data){
 a.equal(data.format,'prl-replace-1');a.equal(data.settlement,null);a.equal(data.live_changes,0);
 a.deepEqual(data.widths,widths);a.deepEqual(data.caps,caps);a.equal(data.unit,Number(unit));
 a.equal(goal,up(H*400n*BigInt(D),unit));a.equal(data.goal,goal);
 const rows=data.rows,n=data.results.length;
 a(n>=1&&n<=4);a.equal(rows.fixed.confirmed,2633);a.equal(rows.fixed.accepted,2634);
 a.deepEqual(Object.keys(rows).sort(),names.slice(0,n).sort());
 for(const [i,id]of names.slice(0,n).entries()){
    const x=rows[id],missing=Math.max(0,goal-x.confirmed);
    a.equal(x.meter_seconds+x.session_gap_s+x.unpaired_s,D);
    a.equal(x.counts.length,widths.length);a.equal(x.display.length,widths.length);
    const [s,l,r,lo,hi]=x.both;
    a.equal(l+r,lo+hi);a(s>0&&s<=x.meter_seconds&&lo<=l&&lo<=r&&r<=x.area_tenths);
    const high=hi+s+4000*(D-s),high_gap=Math.max(0,4000*D-high);
    a.equal(x.display.at(-1),high);a.equal(x.counts.at(-1),x.confirmed);
    const replace=widths.map((w,j)=>{
      const n=x.counts[j],v=x.display[j];
      return [w,n,v,up(BigInt(missing+n)*unit,BigInt(w)*1000000000n),Math.ceil((high_gap+v)*100/w)];
    });
    const times=caps.map((c,j)=>{
       const [share,screen]=x.caps[j];
       for(const [k,[w,before,after]]of [share,screen].entries()){
          const gap=k?high_gap:missing;
          if(!gap){a.deepEqual([w,before,after],[0,null,0]);continue}
          a(before>=0&&before<gap);
          if(w===null)a.equal(after,null);
          else a(w>0&&w<=D&&gap<=after);
          for(const [sec,n,v]of replace){
             const gain=k?10*c*sec-v:Number(BigInt(c)*H*BigInt(sec)/unit)-n;
             if(w===null||sec<w)a(gain<=before);
             if(w===sec)a.equal(gain,after);
          }
       }
       return [c,up(BigInt(missing)*unit,BigInt(c)*H),...share,...screen];
    });
    a.deepEqual(data.results[i],{id,missing,high,high_gap,replace,times});
 }
 return n
}
if(require.main===module){
 const [records,stage,doc]=process.argv.slice(2);
 const data=S.src(doc||file);const n=verify(data);
 if(records)a.deepEqual(rebuild(records,stage),data.rows);
 console.log('Order statistics and fixed lengths checked for',n,'full days.',records?'Raw replay.':'Published arithmetic only.')
}
module.exports={verify,rebuild,measure,envelope,capBlock,tail};

