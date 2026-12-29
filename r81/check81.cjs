'use strict';
const fs=require('node:fs'),z=require('node:zlib'),crypto=require('node:crypto'),a=require('node:assert/strict'),path=require('node:path');
const {verify}=require('./proof81.cjs');
const base=path.resolve(__dirname,'..'),old=fs.existsSync(path.join(base,'r74'))?path.join(base,'r74'):path.join(base,'release/r74');
const get=k=>fs.readFileSync(path.join(old,k)),sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const manifest=get('SHA256SUMS');
a.equal(sha(manifest),'9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2');
for(let ln of String(manifest).trimEnd().split('\n')){
 const [h,name]=ln.split('  ');a.equal(path.basename(name),name);a.equal(sha(get(name)),h);
}
const {readRun}=require(path.join(old,'check74.cjs'));
function periods(d){
 const r=d.segment.rows,slots=new Map(),spans=[];
 let retries=0,backups=0,first_only=0;
 for(const [i,t,n,x,y] of d.rechecks){
    a(t>=88000000&&n>0&&!slots.has(i)&&d.samples[i].retry_bad);
    slots.set(i,[x.power1_ns,y.census0_ns,'retry']);retries++;
 }
 for(const [i,k,l,x,y,h,count,next] of d.paired_queries){
    a.equal(k,(count?1:0)+(next?2:0));a(k>=1&&k<=3&&l<=x&&x<=y&&y<=h);
    if(k===2){a(!slots.has(i)&&y-x>=90000000);slots.set(i,[x,y,'backup']);backups++}
    else if(k===1)first_only++;
 }
 const work=[...slots].sort((a,b)=>a[0]-b[0]);
 const gaps={},events=[];let hold_ns=0,monitor_ns=0,flight_ns=0;
 for(let [c,k] of [[5,'return'],[7,'signature']]){
    let n=0,others_max_ns=0,minimum_ns=Infinity,maximum_ns=0,total_ns=0;
    for(let i=1;i<r.length;i++){
       let lo=r[i-1][c],hi=r[i][c],delta=hi-lo;a(delta>0);
       if(delta<=1e8){others_max_ns=Math.max(delta,others_max_ns);continue}
       const [j,[x,y,t]]=work[n++];
       a(lo<=x&&x<y&&y<=hi);minimum_ns=Math.min(minimum_ns,delta);
       maximum_ns=Math.max(maximum_ns,delta);total_ns+=delta;
       if(c===5){
           let q=d.samples[j];a(r[i+2][3]<=q.start_ns&&q.start_ns<=x&&y<=q.sample_ns&&q.sample_ns<=hi);
           a(lo<=q.start_ns&&q.start_ns<=r[i-1][7]&&r[i][6]<=r[i+3][0]&&r[i+3][0]<r[i+3][1]);
           if(i&&events.length){
              let p=events.at(-1)[0];a(i>=p+3&&r[p+3][1]<=lo);
           }
           hold_ns+=y-x;monitor_ns+=q.sample_ns-q.start_ns;flight_ns+=r[i+3][1]-lo;
           events.push([i,j,t,y-x,q.sample_ns-q.start_ns,r[i][7]-r[i-1][7],r[i+3][1]-lo]);
           spans.push([x*1000,y*1000]);
       }else a.equal(i,events[n-1][0]);
    }
    a.equal(n,work.length);
    gaps[k]={n,others_max_ns,minimum_ns,maximum_ns,total_ns};
 }
 return [{gaps,events,retries,backups,first_only,hold_ns,monitor_ns,flight_ns},spans];
}
function clipped(w,{first,last,cap}){
 let at_least_ps=0,at_most_ps=0,most_candidates=0;
 for(let [l,h] of w){
    let available=0,forced=0,pieces=[];
    for(let i=0;i<cap.length;i++){
       const x=Math.max(l,first[i][2]),y=Math.min(h,last[i][3]);
       if(y<=x)continue;
       available+=Math.min(cap[i],y-x);pieces.push([x,y]);
       forced+=Math.max(0,Math.min(h,first[i][3])-Math.max(l,last[i][2]));
    }
    most_candidates=Math.max(most_candidates,pieces.length);
    // Complement of the union, working backwards.
    let uncovered=0,d=h;
    for(let [x,y] of pieces.reverse()){uncovered+=Math.max(0,d-y);d=Math.min(d,x)}
    uncovered+=d-l;
    at_least_ps+=Math.max(uncovered,h-l-available);
    at_most_ps+=h-l-forced;
 }
 return {at_least_ps,at_most_ps,most_candidates};
}
function check(k,data){
 const raw=readRun(JSON.parse(get('catalog74.json'))[k],k);
 const d=JSON.parse(z.gunzipSync(raw)),q=d.segment,r=q.rows;
 const [m,waits]=periods(d),t0=q.start_ns*1000,t1=q.end_ns*1000;
 const original=JSON.parse(get('streams74.json'))[k];a.equal(original.source,sha(raw));
 const expected={source:sha(raw),n:r.length,span_ps:t1-t0,observed_ns:r.reduce((v,x)=>v+x[10],0),
     monitoring:m,sensitivity:[],target_qualified:null};
 for(let [index,g] of [0,1,5,10].entries()){
   const rows=r.map((x,i)=>[1000*x[1],1000*(r[i+1]?.[2]??x[3]),1000*x[5],
       x.slice(8).map(v=>Math.max(0,1000*v-g*v-2000000)),x.slice(8).map(v=>1000*v+g*v+2000000)]);
   const result=data.sensitivity[index],{first,last,minimum,maximum,path}=result;
   const s=verify(rows,t0,t1,result);
   a.equal(first.sha,original.trial[index].witness);
   let signed=[],flight_ps=0,expanded_ps=0;
   for(const [i] of m.events){
      let win=(r[i+3][1]-r[i-1][5])*1000,marg=s.first[i+3][2]-s.last[i-1][3];
      for(let j=i;j<i+3;j++){win-=rows[j][4][2];marg-=s.cap[j]}
      a(win>0&&marg>=win);
      flight_ps+=win;expanded_ps+=marg;
      signed.push([r[i-1][7]*1000,r[i][7]*1000]);
   }
   a(expanded_ps<=minimum.outside_ps);
   expected.sensitivity.push({first,last,minimum,maximum,path,permille:g,flight_ps,expanded_ps,
       receipt:clipped(signed,s),hold:clipped(waits,s)});
 }
 a.deepEqual(data,expected);
 console.log('Verified host windows, monitor holds, paths and eight extremal witnesses',k,r.length,m.events.length);
}
const data=JSON.parse(fs.readFileSync(path.join(__dirname,'timing81.json')));
a.deepEqual(Object.keys(data).sort(),['duration','pilot']);
for(let k of ['pilot','duration'])check(k,data[k]);
