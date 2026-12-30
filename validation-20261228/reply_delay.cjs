'use strict';
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict');
const sourceDir=fs.existsSync(path.resolve(__dirname,'prl_source.cjs'))?__dirname:path.resolve(__dirname,'../public');
const base=require(path.resolve(sourceDir,'prl_source.cjs'));
const unit=2n**53n,H=10n**12n,D=86400;
const badge='a99adf8b19ff71c21eaccf5d884811c61c65e0963dfa1c241ba728f1e0a94f72';
const ceil=(v,t)=>Number((v+t-1n)/t);
const read=(dir,file)=>fs.readFileSync(path.join(dir,file));
const hash=v=>require('node:crypto').createHash('sha256').update(v).digest('hex');
const errors=[0,50,1000];
function inevitable(left,right,e){
  // A minimum is attained by moving both completion times to endpoints of the allowed bins.
  let floor=Infinity;
  for(const x of [-e,1000+e])for(const y of [-e,1000+e]){
    const p=1000*left[0]+x,q=1000*right[0]+y;
    const first=Math.max(p-Math.max(0,left[2]-1),q-Math.max(0,right[2]-1));
    floor=Math.min(floor,Math.max(0,Math.min(p,q)-first));
  }
  return floor;
}
function setBound(events,e){
  // Generate all pairs from the left, using an upper bound on the final reply delay.
  const limit=events.reduce((v,z)=>Math.max(v,z[2]),0);
  let count=0,peak=0;const suffix=new Array(events.length+1).fill(0);
  for(let i=events.length-1;i>=0;i--){
    let best=suffix[i+1];
    for(let j=i+1;j<events.length;j++){
      if(1000*(events[j][0]-events[i][0])>limit)break;
      const w=inevitable(events[i],events[j],e);
      if(w>0){
        count++;peak=Math.max(peak,w);best=Math.max(best,w+suffix[j+1]);
      }
    }
    suffix[i]=best;
  }
  return [count,peak,suffix[0]];
}
function elapsed(sets,L=-1,R=Infinity){
  const marked={ok:0,stale:0,invalid:0};
  const waits=[],force=errors.map(()=>[0,0,0]);
  let confirmed=0;
  for(const session of sets.parts){
    let n=session.reports.at(-1)?.[2]??0;
    const local=[];
    for(const event of session.outcomes){
      const [t,kind,ms]=event;
      if(kind==='ok')n--;
      if(t<=L||t>R||!Object.hasOwn(marked,kind))continue;
      if(kind==='ok'&&n>=0)confirmed++;
      marked[kind]++;
      if(ms===null)continue;
      a(Number.isSafeInteger(ms)&&ms>=0);
      local.push(event);waits.push(ms);
    }
    a(n<=0);
    if(!local.length)continue;
    errors.forEach((e,i)=>{
      const [c,m,b]=setBound(local,e);
      force[i][0]+=c;force[i][1]=Math.max(force[i][1],m);force[i][2]+=b;
    });
  }
  waits.sort((x,y)=>x-y);
  const timed=waits.length,total_ms=waits.reduce((x,y)=>x+y,0);
  const v={accepted:marked.ok,stale:marked.stale,invalid:marked.invalid,timed,
    unknown:marked.ok+marked.stale+marked.invalid-timed,total_ms,long_count:waits.filter(t=>t>=1000).length,
    quantile_ms:[50,95,99,100].map(p=>waits[Math.floor((timed*p-1)/100)]),
    force,max_wait_ms:total_ms+timed-force.at(-1)[2]};
  if(!Number.isFinite(R))return v;
  const t=BigInt(R-L)*1000n,b=BigInt(v.max_wait_ms),credit=unit*BigInt(confirmed),need=t*400n*H-credit*1000n;
  return {...v,confirmed,seconds:R-L,goal:ceil(t*400n*H,1000n*unit),base_milli:Number(credit*1000000n/(t*H)),
    grant_milli:ceil(1000000n*credit+400000n*b*H,t*H),pause_milli:ceil(1000000n*credit,(t-b)*H),
    required_ms:need<=0n?0:ceil(need,400n*H)};
}
function sample(file,session,origin,lo,hi){
  const v=file.toString('ascii').trim().split(/\r?\n/);
  const fields=v.shift().split(',');
  const stamp=(t)=>BigInt(t)*1000000000n;
  const values=[];
  const yes=[null],stale=new Map();
  for(const [t,kind,lag] of session.outcomes){
    if(kind==='ok')yes.push([origin+t,lag]);
    if(kind==='stale'){
      const last=yes.length-1;
      if(!stale.has(last))stale.set(last,[]);
      stale.get(last).push([origin+t,lag]);
    }
  }
  let slots=0;
  for(const s of v){
    const parts=s.split(',');
    a.equal(parts.length,fields.length);
    const raw=Object.fromEntries(fields.map((t,j)=>[t,parts[j]]));
    const m=BigInt(raw.utc_ns);
    if(m>=stamp(hi))continue;
    a(m>=stamp(lo));a.equal(Number(raw.n),slots++);
    if(raw.ok!=='1')continue;
    a.equal(BigInt(raw.share_work),unit);
    const counter=Number(raw.accepted),ping=Number(raw.ping_ms),[when,ms]=yes[counter];
    const ts=Number(m/1000000000n);
    const alt=ping!==ms&&(stale.get(counter)||[]).some(([t,q])=>q===ping&&t<=ts);
    const prev=values.at(-1),repeat=prev?.counter===counter;
    if(prev)a(prev.counter<=counter);
    values.push({counter,ping,when,lat:ms,age:ts-when,align:when===Number(raw.last_share_utc),
      repeat,stable:repeat&&ping===prev.ping,alt});
  }
  const valid=values.length,unique=new Set(values.map(x=>x.counter));
  const n=f=>values.filter(f).length,sum=f=>values.reduce((t,x)=>t+f(x),0);
  a.equal(slots*30,hi-lo);
  return {seconds:hi-lo,valid,slots,aligned:n(x=>x.align),distinct:unique.size,
    inside:[...unique].filter(k=>yes[k][0]>lo&&yes[k][0]<=hi).length,
    lagged:n(x=>x.age>=60),lagged_equal:n(x=>x.age>=60&&x.ping===x.lat),mean_age_floor:Math.floor(sum(x=>x.age)/valid),
    long_pings:n(x=>x.ping>=1000),ping_total:sum(x=>x.ping),repeat:n(x=>x.repeat),repeat_constant:n(x=>x.stable),
    equal:n(x=>x.ping===x.lat),other_stale:n(x=>x.alt),neither:n(x=>!x.alt&&x.ping!==x.lat)};
}
function build(dir,snap,all){
  const it=path.join(dir,'histextra.json.gz');
  const primary=base.src(fs.existsSync(it)?it:path.join(dir,'mining.json.gz'));
  base.checked(primary,primary.binding.epoch);
  const now=base.src(path.join(snap,'mining.json.gz'));
  const plan=read(snap,'plan.json');a.equal(hash(plan),badge);
  const d=JSON.parse(plan),end=JSON.parse(read(snap,'endpoint.json')).utc;
  const s=read(dir,'follow/meter/method.json').toString('ascii').match(/"utc_origin_ns"\s*:\s*(\d+)/);
  const begin=ceil(BigInt(s[1]),1000000000n)+5;
  let origin;
  for(const part of primary.parts){
    const t=primary.binding.epoch+part.first;
    if(t<=begin-D)origin=t;
  }
  a(Number.isSafeInteger(origin));
  const lo=d.meter_begin,hi=lo+3600*(all?Math.floor((end-lo)/3600):6);
  const last=origin+now.parts.at(-1).reports.at(-1)[0];
  a(hi<=end&&end<=last&&last<=end+96);
  const p=now.parts.filter(t=>t.first+origin<=lo&&t.last+origin>=hi);
  a.equal(p.length,1);a.equal(p[0].version,'2.24.0');
  const api=sample(read(snap,'status.csv'),p[0],origin,lo,hi);
  const sets={fixed:elapsed(primary,base.plan.fixed,base.plan.fixed+D),recovery:elapsed(now,begin-origin,begin+D-origin),
              sample:elapsed(now,lo-origin,hi-origin)};
  if(all)d.windows.forEach(([x,y],i)=>{if(end>=y)sets[i?'last':'version']=elapsed(now,x-origin,y-origin);});
  return {format:'reply-lag-1',padding_ms:errors,rounding_ms:1,settled:null,history:elapsed(primary),api,sets};
}
function check(q){
  a.equal(q.format,'reply-lag-1');a.equal(q.settled,null);
  a.deepEqual(q.padding_ms,errors);a.equal(q.rounding_ms,1);
  const t=q.api;
  a.equal(t.distinct+t.repeat,t.valid);
  a.equal(t.equal+t.neither+t.other_stale,t.valid);
  a(t.inside<=q.sets.sample.accepted&&t.repeat_constant<=t.repeat);
  for(const s of [q.history,...Object.values(q.sets)]){
    a.equal(s.timed+s.unknown,s.accepted+s.invalid+s.stale);
    a.equal(s.max_wait_ms,s.total_ms+s.timed-s.force[2][2]);
    for(const [n,peak,v] of s.force)a(0<=peak&&peak<=v&&(!n)===(v===0));
    if(!s.seconds)continue;
    const w=BigInt(s.confirmed)*unit,p=BigInt(s.seconds)*H,g=400n*H*BigInt(s.max_wait_ms);
    a.equal(s.grant_milli,ceil(w*1000n+g,p));
    a.equal(s.base_milli,Number(w*1000n/p));
    a.equal(s.pause_milli,ceil(w*1000000n,p*1000n-BigInt(s.max_wait_ms)*H));
  }
}
const report=JSON.parse(read(__dirname,'reply_delay.json'));
check(report);
if(process.argv.length>2){
  const [dir,snap,html]=process.argv.slice(2);
  a.deepEqual(build(dir,snap,false),report);
  if(html){
    const data=JSON.parse(fs.readFileSync(html,'utf8').split('<script type="application/json" id="data">')[1].split('</script>')[0]);
    const result=build(dir,snap,true);check(result);a.deepEqual(result,data.replyDelay);
  }
  console.log('Replayed numeric records, interval corners and API samples.');
}
console.log('Fixed six-hour stream',report.api.valid,report.api.distinct,report.api.equal);
