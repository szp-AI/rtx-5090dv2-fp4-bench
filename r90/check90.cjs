'use strict';
// Independent implementation. All work/duration comparisons use integer BigInt.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const hash=s=>require('node:crypto').createHash('sha256').update(s).digest('hex');
const snapshot='15d0405e707cccbf8f7af4f9a3c702b4e6963fa8405b09d1f43303a57cc19bef';
const pub='42ec1adf8d29554a284a54aa1c35e539af5d32894eb9882511a381ca0c217519';
const day=86400,T=755666,unit=2n**53n,rate=400n*10n**12n;
const target=n=>Number((BigInt(n)*rate+unit-1n)/unit);
const profiles=['confirmed','accepted','all_replies'];
const areas={first:[86400,652761],extension:[652762,672378],after:[672379,T],
             common:[470136,T],earlier:[86400,470135],old_version:[86400,261836]};
const widths=[1800,2139,2140,3600,21600,43200,64800,86400];
function ints(...x){assert(x.every(Number.isSafeInteger))}
function sameKeys(x,keys){assert.deepEqual(Object.keys(x).sort(),[...keys].sort())}
function unpack(row,n){
  const [lo,values]=row;
  ints(lo,...values);
  assert.equal(row.length,2);assert(lo>=0&&values.length>0&&values[0]>0&&values.at(-1)>0);
  const h=new Int32Array(4000);
  assert(lo+values.length<=h.length&&values.every(x=>x>=0&&x<=n));
  assert.equal(values.reduce((a,x)=>a+x,0),n);
  h.set(values,lo);
  return h;
}
function peak(h){return h.findLastIndex(x=>x>0)}
function publicCheck(d){
  sameKeys(d,['schema','hist','intervals','spans','full_history_watts','independent_settlement']);
  assert.equal(d.schema,'R90-aggregate');
  assert.equal(d.full_history_watts,null);assert.equal(d.independent_settlement,null);
  sameKeys(d.hist,Object.keys(areas));
  const h={};
  for(const [k,[a,b]] of Object.entries(areas)){
    sameKeys(d.hist[k],profiles);
    const rows=h[k]=profiles.map(s=>unpack(d.hist[k][s],b-a+1));
    let prev=null;
    for(const f of rows){
      let x=0;
      const sums=f.map(z=>(x+=z));
      if(prev) assert(sums.every((z,i)=>z<=prev[i]));
      prev=sums;
    }
  }
  for(let i=0;i<3;i++)for(let j=0;j<4000;j++){
    assert.equal(h.first[i][j]+h.extension[i][j]+h.after[i][j],h.common[i][j]+h.earlier[i][j]);
    assert(h.old_version[i][j]<=h.earlier[i][j]);
  }
  assert.equal(peak(h.common[0]),2717);
  assert.equal(h.common[0][2717],41);
  assert.equal(peak(h.earlier[0]),2760);
  assert.equal(h.earlier[0][2760],38);
  assert.equal(h.old_version[0][2760],38);
  assert.equal(Math.max(peak(h.earlier[2]),peak(h.common[2])),2766);
  assert.equal(target(day),3837);
  let v=d.intervals;
  sameKeys(v,['prior_day','added','removed','last','fixed','observation','from_launch']);
  for(const z of Object.values(v)){
    ints(...z);assert.equal(z.length,9);assert(z.every(n=>n>=0));
    assert(z[1]>=z[2]);assert.equal(z[0],z[5]+z[6]+z[7]);
  }
  assert.deepEqual(v.prior_day.map((x,i)=>x+v.added[i]-v.removed[i]),v.last);
  assert.deepEqual(v.observation.map((x,i)=>x-v.from_launch[i]),[198,0,0,0,0,198,0,0,0]);
  assert.deepEqual(v.fixed.slice(0,5),[86400,2634,2633,9,0]);
  assert.equal(v.last[2],2212);
  sameKeys(d.spans,['whole','observation']);
  for(const [k,r] of Object.entries(d.spans)){
    const n=k==='whole'?T:68400;
    assert.equal(r.seconds,n);assert.equal(r.longest,2139);assert.equal(r.credits,k==='whole'?22265:v.observation[2]);
    assert.deepEqual(r.rows.map(x=>x[0]),widths.filter(x=>x<=n));
    for(const row of r.rows){
      const [w,due,total,hits,high]=row;
      ints(...row);assert.equal(row.length,5);
      assert.equal(due,target(w));assert.equal(n-w+1,total);
      assert(hits>=0&&hits<=total);
      assert.equal(hits>0,high>=due);
      if(w>=r.longest)assert.equal(w===r.longest,hits>0);
      if(w===day)assert.equal(high,2760);
    }
  }
}
function validate(q){
  assert.equal(q.schema,'R90-local');
  const p=q.parts;assert.equal(p.length,55);
  let previous=-61,nr=0,interleaved=[];
  const lists={confirmed:[],accepted:[],all_replies:[]};
  for(const [i,s] of p.entries()){
    sameKeys(s,['a','z','v','jobs','reports','events']);
    assert.equal(s.v,i<2?'v2.22.7':i<54?'v2.23.0':'v2.24.0');
    ints(s.a,s.z,s.jobs);
    assert(s.jobs>=1&&s.a<s.z&&s.a>=-60&&s.z<=T+70);
    if(i===54){assert.equal(s.a,718151);assert.equal(previous,s.a)}else assert(s.a>previous);
    previous=s.z;
    let a=0,b=0,t=s.a,k=0;
    const events=s.events,rows=s.reports;
    let ts=s.a;
    for(const [time,kind] of events){
      ints(time,kind);
      assert(time>=ts&&time<=s.z&&time!==718151&&kind>=0&&kind<=3);ts=time;
      if(kind!==3)lists.all_replies.push(time);
      if(kind===0)lists.accepted.push(time);
    }
    assert(rows.length>0);
    for(const [j,row] of rows.entries()){
      nr++;
      const [sec,head,entry,ok,invalid,meter]=row;
      ints(sec,head,entry,ok,invalid);assert.equal(row.length,6);
      assert(t<sec&&sec<=s.z&&(!j||sec-t<=70)&&sec!==718151);
      if(meter!==null){ints(meter);assert(meter>=0&&meter<=100000)}
      assert(head>=k&&head<=entry&&entry<=events.length);
      if(head!==entry)interleaved.push([i,sec,head,entry,events.slice(head,entry)]);
      while(k<entry){
        const [time,kind]=events[k++];
        assert(time<=sec);
        if(kind===0){a++;lists.confirmed.push(time)}
        if(kind===2)b++;
      }
      assert(k===events.length||events[k][0]>=sec);
      assert.equal(a,ok);assert.equal(b,invalid);t=sec;
    }
  }
  assert.equal(nr,12073);
  assert.deepEqual(interleaved,[[1,261716,534,535,[[261716,0]]]]);
  assert.deepEqual([p[0].reports[0][0],p[1].reports.at(-1)[0],p[39].reports[0][0],p[51].reports.at(-1)[0],p[53].a],
     [0,261836,383736,672378,687464]);
  assert(p[54].reports.at(-1)[0]>T&&p[54].reports.at(-2)[0]<=T);
  return lists;
}
function prefix(list,size=T){
  const c=new Int32Array(size+1);
  for(const t of list)if(t>0&&t<=size)c[t]++;
  for(let j=1;j<=size;j++)c[j]+=c[j-1];
  return c;
}
// Query the earliest prefix no greater than the current one. Record-low
// *indices* are increasing in time and their work balances strictly decrease.
function longest(c,a,b){
  const lows=[];let best=0;
  for(let j=a;j<=b;j++){
    const y=BigInt(c[j])*unit-rate*BigInt(j);
    if(!lows.length||y<lows.at(-1)[1]){lows.push([j,y]);continue}
    let l=0,h=lows.length-1;
    while(l<h){const m=(l+h)>>>1;if(lows[m][1]<=y)h=m;else l=m+1}
    best=Math.max(best,j-lows[l][0]);
  }
  return best;
}
function privateCheck(d,q){
  const src=validate(q);
  const w={};
  for(const k of profiles){
    const c=w[k]=prefix(src[k]);
    for(const [name,[a,b]] of Object.entries(areas)){
      let h=unpack(d.hist[name][k],b-a+1);
      for(let j=a;j<=b;j++){const z=c[j]-c[j-day];assert(h[z]>0);h[z]--}
      assert(h.every(x=>x===0));
    }
  }
  const p=q.parts;
  const spans={observation:[687266,T],from_launch:[687464,T],fixed:[563865,650265],
               last:[T-day,T],prior_day:[672378-day,672378],added:[672378,T],removed:[672378-day,T-day]};
  for(const [k,[a,b]] of Object.entries(spans)){
    const delta=f=>f[b]-f[a];
    let st=0,inv=0,gap=b-a,covered=0,area=0;
    for(const s of p){
      gap-=Math.max(0,Math.min(b,s.z)-Math.max(a,s.a));
      for(const [t,j] of s.events)if(t>a&&t<=b){if(j===1)st++;if(j===2)inv++}
      for(let j=1;j<s.reports.length;j++){
        const row=s.reports[j];if(row[5]===null)continue;
        const n=Math.max(0,Math.min(b,row[0])-Math.max(a,s.reports[j-1][0]));
        covered+=n;area+=n*row[5];
      }
    }
    assert.equal(delta(w.all_replies),delta(w.accepted)+st+inv);
    assert.deepEqual(d.intervals[k],[b-a,delta(w.accepted),delta(w.confirmed),st,inv,gap,b-a-gap-covered,covered,area]);
  }
  const c=w.confirmed;
  for(const [k,a] of [['whole',0],['observation',687266]]){
    const rows=[];
    for(const width of widths)if(width<=T-a){
      let hits=0,peak=0;const need=target(width);
      for(let r=a+width;r<=T;r++){
        const n=c[r]-c[r-width];
        if(n>=need)hits++;
        if(n>peak)peak=n;
      }
      rows.push([width,need,T-a-width+1,hits,peak]);
    }
    assert.deepEqual({credits:c[T]-c[a],longest:longest(c,a,T),seconds:T-a,rows},d.spans[k]);
  }
}
function main(argv){
  assert(argv.length===0||argv.length===2&&argv[0]==='--records');
  const raw=fs.readFileSync(path.join(__dirname,'aggregate90.json'));
  assert.equal(hash(raw),pub);
  const d=JSON.parse(raw);
  publicCheck(d);
  if(argv.length){
    const b=require('node:zlib').gunzipSync(fs.readFileSync(argv[1]),{maxOutputLength:5000000});
    assert.equal(hash(b),snapshot);
    privateCheck(d,JSON.parse(b));
    console.log('All per-second windows, clock integrals, interval totals and longest spans verified.');
  }
  console.log('669267 full days. No target hits. 2760 and 2717 in the two partitions.');
}
module.exports={publicCheck,privateCheck,validate,prefix,longest,target};
if(require.main===module)main(process.argv.slice(2));
