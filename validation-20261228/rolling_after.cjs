// Independently extend the PRL window histograms in the newer capture's coordinates.
'use strict';
const fs=require('node:fs'),P=require('node:path'),H=require('node:crypto'),a=require('node:assert/strict'),Z=require('node:zlib');
const base=fs.existsSync(P.join(__dirname,'window_counts.cjs'))?__dirname:P.join(__dirname,'public');
const freq=require(P.join(base,'window_counts.cjs')).freq,span=require(P.join(base,'prl_span.cjs')).summary;
const ext=require(P.join(base,'session_extension.cjs'));
const priorBytes=fs.readFileSync(P.join(base,'session_extension.json'));
const prior=JSON.parse(priorBytes),hash=b=>H.createHash('sha256').update(b).digest('hex');
const D=86400,keys=['confirmed','accepted','all_replies'],widths=[1800,3600,21600,43200,64800,86400];
const columns='seconds accepted confirmed stale invalid session_gap_s unpaired_s meter_seconds area_tenths'.split(' ');
const frequencies=([start,v])=>new Map(v.map((n,i)=>[i+start,n]));
const add=v=>v.reduce((s,k)=>s+k,0);
function values(parts,l,r){
  let accepted=0,confirmed=0,stale=0,invalid=0,meter=0,area=0,active=0;
  const overlap=(a,b)=>Math.max(0,Math.min(r,b)-Math.max(l,a));
  for(const p of parts){
    active+=overlap(p.first,p.last);
    let total=0;
    for(const [t,k] of p.outcomes){
      if(k==='ok')total++;
      if(t<=l||t>r)continue;
      if(k==='ok'){accepted++;if(total<=p.reports.at(-1)[2])confirmed++}
      if(k==='stale')stale++;if(k==='invalid')invalid++;
    }
    for(let i=1;i<p.reports.length;i++){
      const [t,v]=p.reports[i];if(v===null)continue;
      const n=overlap(p.reports[i-1][0],t);meter+=n;area+=v*n;
    }
  }
  return [r-l,accepted,confirmed,stale,invalid,r-l-active,active-meter,meter,area];
}
function step(p,offset){
  const times=q=>q.map(([t,...x])=>[t+offset,...x]);
  return {...p,first:p.first+offset,last:p.last+offset,jobs:p.jobs.map(t=>t+offset),reports:times(p.reports),outcomes:times(p.outcomes)};
}
function make(original,tail,newer,start,hours){
 const past=original.parts.slice(0,-1).concat(tail),last=past.at(-1).reports.at(-1)[0];
 const at=past.findLastIndex(p=>p.first<=start-D),off=past[at].first;
 const shifted=past.map(p=>step(p,-off)),next=[];
 newer.forEach((p,i)=>{
   if(p.jobs.length){next.push(p);return}
   const t=p.first;
   a(i>0&&i+1<newer.length&&t>=newer[i-1].last&&t<=newer[i+1].first);
   a.deepEqual(p,{first:t,last:t,jobs:[],outcomes:[],reports:[],version:null});
 });
 a.deepEqual(shifted.slice(at),next.slice(0,past.length-at));
 const h=shifted.slice(0,at).concat(next);
 const times={confirmed:[],accepted:[],all_replies:[]};
 const stop=start-off+3600*hours,L=h[0].reports[0][0],old=last-off;
 a(L+D<=old&&old<start-off&&stop<=h.at(-1).reports.at(-1)[0]);
 for(const s of h){
    let left=s.reports.at(-1)?.[2]||0;
    for(const [t,k] of s.outcomes){
      if(k==='ok'){
        if(left>0){times.confirmed.push(t);left--}
        times.accepted.push(t);
      }else if(k!=='invalid'&&k!=='stale')continue;
      times.all_replies.push(t);
    }
    a.equal(left,0);
 }
 const groups={};
 for(const k of keys)groups[k]=freq(times[k],old+1-D,stop,D);
 const confirmed=l=>span(times.confirmed.filter(t=>t>l&&t<=stop).map(t=>t-l),stop-l,widths);
 return {schema:'prl-return-windows-1',unit:2**53,before:hash(priorBytes),hours,columns,groups,
  spans:{whole:confirmed(L),observation:confirmed(start-off)},
  prior_day:values(h,old-D,old),added:values(h,old,stop),removed:values(h,old-D,stop-D),
  last:values(h,stop-D,stop),observation:values(h,start-off,stop),pool:null,day_energy:null};
}
function replay(dir,hours){
 const read=k=>fs.readFileSync(P.join(dir,k)),gz=k=>JSON.parse(Z.gunzipSync(read(k)));
 const v=gz(fs.existsSync(P.join(dir,'mining.json.gz'))?'mining.json.gz':'histextra.json.gz');
 const end=gz('session_end.json.gz'),recent=gz('follow/trailing-'+hours+'.json.gz');
 const stamp=BigInt(read('follow/meter/method.json').toString().match(/"utc_origin_ns"\s*:\s*(\d+)/)[1]);
 const start=Number((stamp+999999999n)/1000000000n)+5-v.binding.epoch;
 a.equal(recent.unit,2**53);a.equal(recent.schema,v.schema);
 ext.recover(prior,v,end);
 return make(v,end.tail,recent.parts,start,hours);
}
function verify(d){
 const totals=ext.validate(prior);
 a.equal(d.schema,'prl-return-windows-1');a.equal(d.before,hash(priorBytes));a.deepEqual(d.columns,columns);
 a.equal(d.unit,2**53);a.equal(d.pool,null);a.equal(d.day_energy,null);
 a(Number.isInteger(d.hours)&&d.hours>0&&d.hours<=19);
 const {added:x,removed:y,prior_day:p,last:r,observation:e}=d;
 a.deepEqual(prior.recent,p.slice(0,5));a.equal(r[0],D);a.equal(e[0],3600*d.hours);a(x[0]>e[0]);
 for(const row of [x,y,p,r,e]){
   a.equal(row.length,columns.length);a(row.every(n=>Number.isSafeInteger(n)&&n>=0));
   a(row[1]>=row[2]&&row[0]===row[5]+row[6]+row[7]&&row[8]<=50000*row[7]);
 }
 a.equal(x[0],y[0]);a.deepEqual(r,p.map((n,i)=>n+x[i]-y[i]));
 let earlier=null;
 for(const [i,k] of keys.entries()){
   const raw=d.groups[k],map=frequencies(raw);
   a(raw[1].every(n=>Number.isSafeInteger(n)&&n>=0)&&raw[1][0]&&raw[1].at(-1));
   a.equal(add(raw[1]),x[0]);a(map.get([r[2],r[1],r[1]+r[3]+r[4]][i])>0);
   if(earlier){
     let balance=0;
     for(const v of [...new Set([...map.keys(),...earlier.keys()])].sort((a,b)=>b-a)){
       balance+=(map.get(v)||0)-(earlier.get(v)||0);a(balance>=0);
     }
   }
   earlier=map;
   for(const [n,q] of map)totals[k].set(n,(totals[k].get(n)||0)+q);
 }
 const total=add([...totals.confirmed.values()]),max=Math.max(...totals.confirmed.keys());
 const pass=add([...totals.confirmed.entries()].map(([k,n])=>k>=3837?n:0));
 for(const k of ['whole','observation']){
   const {credits,rows,seconds,longest}=d.spans[k];
   a.equal(seconds,k==='whole'?total+D-1:e[0]);if(k==='observation')a.equal(credits,e[2]);
   a(longest>=0&&longest<=seconds&&Number.isInteger(longest));
   const expected=[...new Set(widths.concat(longest,longest+1))].filter(w=>w>0&&w<=seconds).sort((x,y)=>x-y);
   a.deepEqual(rows.map(t=>t[0]),expected);
   for(const [w,threshold,n,hits,peak] of rows){
     a.equal(threshold,Math.ceil(w*5**14/2**37));a.equal(n,seconds-w+1);
     a(peak<=credits&&hits<=n&&hits>=0);a.equal(peak>=threshold,hits>0);
     if(hits)a(w<=longest);
     if(w===longest)a(hits>0);
     if(w===D)a.deepEqual([n,hits,peak],[total,pass,max]);
   }
 }
 return [total,max,pass,d.spans.whole.longest,d.spans.observation.longest];
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(args[0]==='--test'){
    const item=JSON.parse(fs.readFileSync(0));
    const out=make(item.original,item.tail,item.parts,item.start,item.hours);
    a.deepEqual(out,item.report);
    console.log('Independent trial',verify(out));
 }else{
    const report=args[2]?JSON.parse(fs.readFileSync(args[2],'utf8').match(/id="data">([\s\S]+?)<\/script>/)[1]).after.data
                     :JSON.parse(fs.readFileSync(P.join(__dirname,'rolling_after.json')));
    if(args[0])a.deepEqual(replay(args[0],Number(args[1]??19)),report);
    console.log('Rolling PRL after resumption',verify(report));
 }
}
module.exports={verify,replay,make};
