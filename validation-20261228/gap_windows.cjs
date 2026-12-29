'use strict';
// Reconstruct the same separation bounds backwards with suffix sums.
// The longest unproved width is found by a linear two-pointer search.
const assert=require('node:assert/strict'), path=require('node:path'),
  fs=require('node:fs'),zlib=require('node:zlib'),hash=require('node:crypto');
const digest=b=>hash.createHash('sha256').update(b).digest('hex');
const raw=fs.readFileSync(path.join(__dirname,'gap_plan.json'),'utf8').replace(/\r\n/g,'\n');
const signature='ad658c435d3d2250734267d402b2aa1fd2e966f4697a7de67195114da5f7dcb7';
assert.equal(signature,digest(raw));
const policy=JSON.parse(raw);
const get=f=>zlib.gunzipSync(fs.readFileSync(f));
const integer=n=>{assert(Number.isSafeInteger(n));return n};
function lastWidth(from,to,slope,dir) {
  const n=from.length, suffix=new Array(n+1);
  suffix[n]=Infinity;
  for(let j=n-1;j>=0;j--)suffix[j]=Math.min(suffix[j+1],dir*(to[j]-j*slope));
  let best=0,front=0;
  for(let i=0;i<n;i++){
    const y=dir*(from[i]-slope*i);
    front=Math.max(front,i+1);
    while(front<n&&suffix[front]<=y)front++;
    // If a previous i moved front further, this candidate cannot improve best.
    best=Math.max(best,front-1-i);
  }
  return best;
}
function ranges(records,p,q) {
  assert(p.event_permille.includes(q));
  const ns=p.event_add_ns*1000,extra=p.host_slack_ns_per_stamp*1000;
  const val=x=>Math.max(0,integer((1000-q)*x-ns));
  let later=Infinity,sum0=0,sum1=0;
  const n=records.length;assert(n>=2);
  const loL=new Array(n),loR=new Array(n),hiL=new Array(n),hiR=new Array(n);
  for(let i=n-1;i>=0;i--){
    const [start,stop,pre,core,post]=records[i];
    assert([start,stop,core,...pre,...post].every(x=>Number.isSafeInteger(x)&&x>=0));
    assert(start<stop&&stop<2e12&&core>0&&pre.length&&post.length);
    assert(Math.max(core,...pre,...post)<1e9);
    let a=start*1000-extra,b=stop*1000+extra;
    for(const x of pre)a+=val(x);
    for(const x of post)b-=val(x);
    later=Math.min(later,b)-val(core);assert(later>=a,'serial compute');
    loL[i]=integer(b+sum1);hiR[i]=integer(b+sum0);
    sum1+=core*(1000+q)+ns;sum0+=val(core);
    loR[i]=integer(a+sum1);hiL[i]=integer(a+sum0);
  }
  const bounds=(i,j)=>[Math.max(0,loR[j]-loL[i]),hiR[j]-hiL[i]];
  const result={full_ps:bounds(0,n-1),windows:{},exceptions:{}};
  for(const w of p.widths) {
    if(n<=w)continue;
    let small=Infinity,big=-1;
    for(let j=n-1;j>=w;j--){
      const [x,y]=bounds(j-w,j);
      assert(x<=y);small=Math.min(small,x);big=Math.max(big,y);
    }
    result.windows[w]=[small,big];
  }
  for(const u of p.threshold_us)
    result.exceptions[u]=[lastWidth(loL,loR,u*1e6,1),lastWidth(hiL,hiR,u*1e6,-1)];
  return result;
}
const analyze=(records,p=policy)=>Object.fromEntries(p.event_permille.map(q=>[q,ranges(records,p,q)]));
function replay(old,newer,summary){
  const b=get(old);
  assert.equal(digest(b),policy.immediate_times);
  const v=get(newer),m=JSON.parse(v);
  assert.equal(summary.settings,signature);assert.equal(summary.claim,null);
  assert.equal(m.mode,'duration');assert.equal(m.kind,'device');
  assert.equal(m.series,policy.deferred_series);assert.equal(m.complete,true);
  assert.equal(m.tag,'late');assert.equal(m.segment.guards,true);assert.equal(m.segment.errors,0);
  const r=m.segment;
  assert.equal(summary.deferred.source,digest(v));
  assert.equal(summary.deferred.elapsed_ns,r.end_ns-r.start_ns);
  assert.equal(summary.deferred.series,m.series);
  const earlier=JSON.parse(b).map(row=>[row[1],row[4],[row[7]],row[8],[row[9]]]);
  const later=r.rows.map(row=>[row[1],row[5],row.slice(8,10),row[10],row.slice(11,13)]);
  for(const [k,z] of [['immediate',earlier],['deferred',later]]){
    assert.equal(z.length,summary[k].shots);
    assert.equal(z.reduce((s,r)=>s+r[3],0),summary[k].compute_ns);
    assert.equal(4177920*z.length,summary[k].words);
    assert.deepEqual(analyze(z),summary[k].models);
  }
  return true;
}
if(require.main===module) {
  if(process.argv[2]==='--fixtures'){
    const t=JSON.parse(fs.readFileSync(0));
    for(const [r,p,x]of t)assert.deepEqual(analyze(r,p),x);
    console.log('Independent bound and interval scans',t.length);
  }else{
    assert.equal(process.argv.length,4);
    const s=JSON.parse(fs.readFileSync(path.join(__dirname,'gap_comparison.json')));
    replay(process.argv[2],process.argv[3],s);
    console.log('Both original timelines cross-checked');
  }
}
module.exports={lastWidth,policy,ranges,analyze,replay};
