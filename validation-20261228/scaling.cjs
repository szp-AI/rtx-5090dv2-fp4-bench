'use strict';
// Independent calculation from either the small matched groups or the original numeric snapshots.
const fs=require('node:fs'),path=require('node:path'),check=require('node:assert/strict');
const sha=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const read=f=>JSON.parse(fs.readFileSync(f,'utf8')),count=(xs,f)=>xs.reduce((n,x)=>n+Number(f(x)),0);
const byNum=(x,y)=>x-y;
function lex(a,b){for(let i=0;i<a.length&&i<b.length;++i){const d=Array.isArray(a[i])?lex(a[i],b[i]):a[i]-b[i];if(d)return d}return a.length-b.length}
function twiceMedian(xs){
 const v=xs.slice().sort(byNum);check(v.length>0);return v[v.length>>1]+v[(v.length-1)>>1]
}
const goodRow=x=>Number.isInteger(x.core)&&x.core>0&&Number.isInteger(x.mem)&&x.mem>0;
function sameSettings(x,y){return ['mem','core','mem_offset','core_offset','mV'].every(k=>x[k]===y[k])}
function features(xs){
 const v=xs.map(x=>x.speed*10),m=xs.filter(x=>x.marked_verified).map(x=>x.speed*10);
 if(!xs.length)return {n:0};
 return {lo:Math.min(...v),hi:Math.max(...v),mid20:twiceMedian(v),n:v.length,ge400:count(v,q=>q>=4000),
  verified:m.length,verified_ge400:count(m,q=>q>=4000),verified_hi:m.length?Math.max(...m):null,pl400:count(xs,x=>x.limit===400)}
}
function extract(dir){
 const digest={},cards={},models={},groups=[],overlap={};
 for(const [tag,pci] of [['std','10de:2b85'],['dv2','10de:2b8c']]){
  const raw=read(path.join(dir,'market_'+tag+'.json')),a=raw.numeric;
  check.equal(raw.pci,pci);check.equal(new URL(raw.source).searchParams.get('version'),'any');
  check.equal(raw.pages.reduce((t,q)=>t+q.count,0),a.length);check.equal(a.length,raw.rows);
  if(tag==='std')check(a.every(q=>q.limit===400));
  const lines=a.map(r=>{
    const v=[r.version,r.limit,r.watts,r.speed*10,Number(r.marked_verified),r.core,r.core_offset,r.mem,r.mem_offset,r.mV];
    check.equal(typeof r.marked_verified,'boolean');check(/^\d+\.\d+\.\d+(rc\d+)?$/.test(v[0]));
    check(v.slice(1).every(t=>t===null||Number.isSafeInteger(t)));check(v.slice(1,4).every(x=>x>0));return JSON.stringify(v)
  });
  digest[tag]=sha('['+lines.sort().join(',')+']');models[tag]=a;
  cards[tag]={all:features(a),pl400:features(a.filter(x=>x.limit===400)),
      b223:features(a.filter(x=>/^2\.23\./.test(x.version))),b224:features(a.filter(x=>x.version==='2.24.0'))};
 }
 const dv=models.dv2,s400=models.std.filter(goodRow),d400=dv.filter(x=>x.limit===400&&goodRow(x));
 function shared(a,b,ver){return count(a,(x)=>b.some(y=>sameSettings(x,y)&&(!ver||x.version===y.version))&&
     a.find(y=>sameSettings(x,y)&&(!ver||x.version===y.version))===x)}
 const cross=[shared(s400,d400,false),shared(s400,d400,true)],under=dv.filter(x=>x.limit<400),eligible=under.filter(goodRow);
 const below=[under.length,eligible.length,count(under,x=>x.speed>=x.limit),count(under,x=>x.speed>=x.watts),shared(eligible,d400,true)];
 const latest=dv.filter(x=>x.version==='2.24.0'),claimed224=count(latest,x=>x.limit<400&&x.limit<=x.speed);
 for(const [label,f] of [['222',x=>/^2\.22\./.test(x)],['223',x=>/^2\.23\./.test(x)],['other',x=>x!=='2.24.0']]){
  const matches=[];
  for(const a of latest.filter(goodRow)){
   const b=dv.filter(y=>f(y.version)&&sameSettings(a,y)&&a.limit===y.limit);
   if(b.length)matches.push([a.limit,b.length,a.speed*20-twiceMedian(b.map(x=>x.speed*10)),a.watts*2-twiceMedian(b.map(x=>x.watts))])
  }
  overlap[label]=matches.sort(lex);
 }
 for(const first of eligible){
   const cohort=eligible.filter(x=>sameSettings(first,x)&&x.version===first.version).sort((a,b)=>a.limit-b.limit);
   if(cohort.length>=2&&cohort[0]===first)groups.push(cohort.map(x=>[x.limit,x.watts,x.speed*10]));
 }
 return {digest,cards,cross,overlap,below,claimed224,groups:groups.sort(lex)}
}
function gcd(a,b){return b?gcd(b,a%b):a}
function center(rows){
 const s=rows.slice().sort(([a,b],[c,d])=>Number(a*d-c*b));
 const [a,b]=s[s.length>>1],[c,d]=s[(s.length-1)>>1],n=a*d+b*c,den=b*d*2n,g=gcd(n,den);
 const x=n/g,y=den/g;check([x,y].every(k=>Number.isSafeInteger(Number(k))));return [Number(x),Number(y)]
}
function evaluate(groups,mode,field,efficient){
 let n=0,excess=0,certain=0,unchanged_better=0,equal=0,low=Infinity,high=0;
 const error=[],absolute=[];
 for(const s of groups){
  check(s.length>1);check(s.every((r,i)=>r.length===3&&r.every(x=>Number.isSafeInteger(x)&&x>0)&&r[0]<400&&(!i||r[0]>s[i-1][0])));
  for(let i=0;i<s.length;i++)for(let j=i+1;j<s.length;j++){
    if(mode==='extremes'&&(i!==0||j!==s.length-1))continue;
    const a=s[i],b=s[j],p=BigInt(a[field]),q=BigInt(b[field]),x=BigInt(a[2]),y=BigInt(b[2]);
    if(p>=q||efficient&&x<10n*p)continue;
    n++;low=Math.min(low,a[0]);high=Math.max(high,b[0]);
    const diff=x*q-y*p,u=diff<0n?-diff:diff,v=x>=y?x-y:y-x;
    if(diff>0n)excess++;
    // Check all endpoint choices of the roundoff box (powers doubled).
    const step=BigInt(field);let strict=true;
    for(const i1 of [-1n,1n])for(const i2 of [-1n,1n])for(const i3 of [-step,step])for(const i4 of [-step,step]){
      if((2n*x+i1)*(2n*q+i4)<=(2n*y+i2)*(2n*p+i3))strict=false;
    }
    if(strict)certain++;if(u>v*p)unchanged_better++;else if(u===v*p)equal++;
    error.push([u,p*10n]);absolute.push([v,10n]);
  }
 }
 if(!n)return {n};
 return {n,excess,certain,unchanged_better,equal,mad_scaled:center(error),mad_unchanged:center(absolute),low,high}
}
function verify(doc,dir){
 check.deepEqual(Object.keys(doc).sort(),['accepted','device_test','format','result','source']);
 check.equal(doc.format,'prl-public-scaling-1');check.equal(doc.accepted,null);check.equal(doc.device_test,null);
 if(dir)check.deepEqual(doc.source,extract(dir));
 const groups=doc.source.groups;check(groups.length>0);check.deepEqual(groups,groups.slice().sort(lex));
 const expected={};
 for(const name of ['extremes','all']){
   const row=expected[name]={};
   for(const [field,label] of [[0,'limit'],[1,'drawn']])for(const flag of [0,1])
     row[(flag?'efficient_':'')+label]=evaluate(groups,name,field,flag);
 }
 check.deepEqual(doc.result,expected);
 return expected;
}
if(require.main===module){
 const report=read(path.join(__dirname,'scaling.json'));
 verify(report,process.argv[2]);
 console.log('Verified all power comparisons and rounding endpoints'+(process.argv[2]?' plus source summaries.':'.'))
}
module.exports={verify,extract};
