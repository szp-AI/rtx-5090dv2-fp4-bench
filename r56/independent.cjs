'use strict';
// Recompute directly from the numerical transcript, without Python or CUDA.
const fs=require('node:fs'), path=require('node:path'), z=require('node:zlib');
const assert=require('node:assert/strict'), hash=require('node:crypto');
const read=p=>fs.readFileSync(path.join(__dirname,p));
for(const line of read('SHA256SUMS').toString().trimEnd().split('\n')){
  const [digest,file]=line.split('  ');
  assert(/^[a-zA-Z0-9_.-]+$/.test(file) && !file.includes('..'));
  assert.equal(hash.createHash('sha256').update(read(file)).digest('hex'),digest);
}
const p=JSON.parse(read('protocol.json'));
const raw=read('calibration.json.gz');
assert.equal(hash.createHash('sha256').update(raw).digest('hex'),'e0ac2fde0eb620926f5b2dffdfd3d633b999a8a221436460541b9f6e2d969937');
const q=JSON.parse(z.gunzipSync(raw)), v=q.bins;
assert(!q.complete && q.stopped==='H_total' && q.sequence==='EAHJQGhjT');
assert(q.first_inverted && !q.overflow && q.reason===2 && q.completed===q.populated && q.completed===v.length+1);
assert.equal(q.program,p.acquire_sha256);
const sum=a=>a.reduce((s,t)=>s+t,0);
assert.equal(sum(p.group_rows),78);
assert.equal(q.warm.length,14);
let err=0,lo=0,hi=0,bad=0,l1=0,n=0,t=0;
const end=[], totals=q.first.slice();
for(const r of v){
  assert(r.length===10 && r.every(x=>Number.isSafeInteger(x) && x>=0));
  assert(r[4]===0 && r[5]===r[7] && r[8]===0 && r[2]<=r[1] && Math.abs(r[0]-16000)<=128);
  r.slice(1).forEach((x,i)=>totals[i]+=x);
  const delta=r[3]+r[4]-r[9];
  err+=delta; lo=Math.min(err,lo); hi=Math.max(err,hi);
  bad+=Number(delta!==0); l1+=Math.abs(delta);
  t+=r[0]; n+=r[9]; end.push(t);
}
assert.deepEqual([n,totals[8],totals[2],totals[3],bad,l1,err,lo,hi],
  [170*8*128*2048,356515840,356515276,0,278,8132,-564,-564,419]);
const first=v.findIndex(r=>r[2]/r[1]>=.99);
const zero=(end[first-1]||0)-sum(v.slice(Math.max(first-2,0),first).map(r=>r[0]*(r[2]/r[1])));
function median(a){a.sort((x,y)=>x-y);return (a[a.length>>1]+a[(a.length-1)>>1])/2}
const stats=[];
for(const shift of [-32000,0,32000]){
  const bins=[[],[]];
  v.forEach((r,i)=>{
    if(r[2]/r[1]<.99)return;
    const point=end[i]-r[0]/2-zero-shift;
    if(point>=80000 && point<350000)bins[0].push(r);
    if(point>=1500000)bins[1].push(r);
  });
  const rates=bins.map(group=>{
    const pair=(i,j)=>[median(group.filter(x=>x[j]>0).map(x=>x[i]/x[j])),sum(group.map(x=>x[i]))/sum(group.map(x=>x[j]))];
    return [group.length,pair(9,2),pair(5,2),pair(5,9),pair(3,2)];
  });
  for(let i=0;i<2;i++){
    assert(rates[1][1][i]<.63*rates[0][1][i]);
    assert(Math.abs(rates[1][2][i]/rates[0][2][i]-1)<.01);
  }
  stats.push(rates);
}
assert.deepEqual(stats.map(x=>x.map(b=>b[0])),[[17,159],[17,157],[17,155]]);
// Extend each right boundary backwards, summing even partially touched bins.
let longest=0,best=0,wide=0,count=0,survive=0;
const target=3352000,width=1e6,ops=32768;
for(let j=0;j<v.length;j++){
  let ns=0,total=0;
  for(let i=j;i>=0;i--){
    ns+=v[i][0];total+=v[i][9]*ops;
    const inner=Math.max(0,ns-v[i][0]-v[j][0]);
    const bound=Math.min(ns*target,total);
    assert(Number.isSafeInteger(bound));
    if(total>=ns*target)longest=Math.max(longest,ns);
    if(inner*target<bound)best=Math.max(best,bound);
    if(inner<width && width<=ns){
      wide=Math.max(wide,total);count++;
      if(total>=target*width)survive++;
    }
  }
}
assert.deepEqual([longest,best,wide,count,survive],[944627,3344491905024,3344491905024,509,0]);
if(process.argv.length>2){
  const py=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
  for(const [i,k] of [...q.sequence].entries())assert.equal(py.totals[k],totals[i]);
  stats.forEach((pair,i)=>pair.forEach((r,j)=>{
    const x=py.sensitivity[i][j?'late':'early'];
    assert.equal(x.n,r[0]);
    ['T_A','Q_A','Q_T','H_A'].forEach((k,t)=>[0,1].forEach(b=>assert(Math.abs(x[k][b]-r[t+1][b])<1e-10)));
  }));
  assert.equal(py.bound.outer_numerator,best);
  assert.equal(py.bound.window_work_bound,wide);
}
console.log('R56 control stopped as recorded. H minus T',err,'1 ms pairs',count,'survivors',survive,'median T/A',stats[1].map(x=>x[1][0]));
