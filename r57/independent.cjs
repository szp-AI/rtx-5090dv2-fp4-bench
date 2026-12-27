'use strict';
// No driver, Python or network. Verify each timing envelope using sorted endpoints.
const fs=require('node:fs'),path=require('node:path'),gz=require('node:zlib');
const assert=require('node:assert/strict'),crypto=require('node:crypto');
const get=k=>fs.readFileSync(path.join(__dirname,k));
const read=k=>JSON.parse(gz.gunzipSync(get(k+'.json.gz')));
const unit=8*2048;
const cmp=(x,y)=>x-y;
const total=z=>z.reduce((s,v)=>s+v,0);
function before(x,t,include=false){
  let l=0,h=x.length;
  while(l<h){const k=(l+h)>>1;if(x[k]<t || (include && x[k]===t))l=k+1;else h=k}
  return l;
}
function consider(endpoints,edge,limit,ds){
  // Event times are integers. Half a nanosecond on either side covers
  // both neighbours of every discontinuity, including singleton ties.
  for(let k=before(endpoints,edge-limit);k<endpoints.length&&endpoints[k]<=edge+limit;k++){
    let p=edge-endpoints[k];
    ds.add(p);
    if(p>-limit)ds.add(p-.5);
    if(p<limit)ds.add(p+.5);
  }
}
function limits(grid,a,b,shift,u){
  const {starts,ends,pairs}=grid;
  const ds=new Set([-shift,shift]);
  consider(starts,a+u,shift,ds);consider(ends,b-u,shift,ds);
  consider(starts,b+u,shift,ds);consider(ends,a-u,shift,ds);
  // Correct the subtraction if a single long segment crosses both edges.
  const spans=pairs.filter(([s,t])=>s<a+u+shift && t>b-u-shift && t-s>b-a-2*u);
  let low=starts.length,high=0;
  for(const d of ds){
    let inside=0;
    if(a+u<b-u){
      inside=before(ends,b-u-d,true)-before(starts,a+u-d);
      for(const [s,t] of spans)if(s<a+u-d && t>b-u-d)++inside;
    }
    const touched=before(starts,b+u-d)-before(ends,a-u-d,true);
    assert(inside>=0 && inside<=touched);
    low=Math.min(low,inside);high=Math.max(high,touched);
  }
  return [low*unit,high*unit];
}
function gridOf(blocks,mul){
  const starts=[],ends=[],pairs=[];
  for(const row of blocks){
    let t=row[0]*mul;
    for(const x of row.slice(1)){
      assert(x>0 && Number.isInteger(x));
      starts.push(t);pairs.push([t,t+x*mul]);t+=x*mul;ends.push(t);
    }
  }
  starts.sort(cmp);ends.sort(cmp);
  return {starts,ends,pairs};
}
function small(){
  // One long segment spanning both edges, two segments just touching.
  const z=gridOf([[-5,5,10,2],[-5,18]],1);
  assert.deepEqual(limits(z,0,10,0,0),[unit,2*unit]);
  let checked=0;
  for(let low=-3;low<10;low++)for(let w=1;w<15;w++)
  for(const d of [0,1,4,20])for(const e of [0,1,2,9]){
    let l=4,h=0;
    for(let x=-d;x<=d;x+=.5){
      let a=0,b=0;
      for(const [s,t] of z.pairs){
        if(s+x-e>=low && t+x+e<=low+w)a++;
        if(s+x-e<low+w && t+x+e>low)b++;
      }
      l=Math.min(l,a);h=Math.max(h,b);
    }
    assert.deepEqual(limits(z,low,low+w,d,e),[l*unit,h*unit]);checked++;
  }
  return checked;
}
const model=read('analysis');
const controls=[['early',80000,350000],['late',1500000,null],['from1',1000000,null],
                ['from2',2000000,null],['middle',1500000,3500000]];
const config=[[32000,0],[32000,4000],[64000,0],[0,4000],[0,16000],[0,32000],[0,64000]];
assert.deepEqual(model.windows,controls);
assert.deepEqual(model.settings,config);
let idx=0,seen=0,bins=0,work=0,nctrl=0;
let groups=[];
for(const name of ['fp4','int8','h16','h32']){
  const t=read(name);
  const separated=config.map(()=>[0,0,0,0]);
  for(const key of ['count','eligible','issue','pipe']){
    assert.equal(t[key].length,key==='count'?3:2);
    for(const [j,[v,g]] of t[key].entries()){
      const row=model.rows[idx++];
      assert.deepEqual([row.tag,row.metric,row.rep,row.bins],[name,key,j,v.length]);
      assert(g.length===170 && g.every(r=>r.length===129));
      const grid=gridOf(g,32);
      bins+=v.length;work+=grid.pairs.length;
      const k=v.findIndex(x=>x[2]/x[1]>=.99);
      assert(k>=0);
      const first=Math.round(total(v.slice(0,k).map(x=>x[0]))-total(v.slice(Math.max(0,k-2),k).map(x=>x[0]*x[2]/x[1])));
      assert.equal(first,row.origin);
      const ends=[-first],ns=[0];
      for(const x of v){ends.push(ends.at(-1)+x[0]);ns.push(ns.at(-1)+x[3])}
      if(key==='count'){
        assert.equal(ns.at(-1),unit*170*128);
        let a=-Infinity,b=Infinity;
        for(const [m,p] of ns.entries()){
          const left=Math.floor(p/unit),right=Math.ceil(p/unit);
          if(left<grid.ends.length)a=Math.max(a,ends[m]-grid.ends[left]);
          if(right)b=Math.min(b,ends[m]-grid.starts[right-1]);
        }
        assert.deepEqual([a,b],row.prefix);
      }
      for(const [j,[id,lo,hi]] of controls.entries()){
        const q=row.periods[j];
        const good=v.map((x,i)=>i).filter(i=>{
          const mid=ends[i]+v[i][0]/2;return mid>=lo && (hi===null || mid<hi);
        });
        const a=ends[good[0]],b=ends[good.at(-1)+1];
        const act=total(good.map(k=>v[k][2])),cnt=total(good.map(k=>v[k][3]));
        assert.deepEqual([q.edges,q.n,q.active,q.counter],[[a,b],good.length,act,cnt]);
        for(const [m,[d,e]] of config.entries()){
          const z=limits(grid,a,b,d,e);
          assert.deepEqual(z,q.limits[m]);
          if(key==='count'){assert(z[0]<=cnt && cnt<=z[1]);nctrl++}
          if(j){
            const x=row.periods[0];
            // Exact cross products may exceed the JavaScript integer range.
            if(BigInt(z[1])*BigInt(x.active)<BigInt(x.limits[m][0])*BigInt(act))separated[m][j-1]++;
          }
          seen++;
        }
      }
    }
  }
  groups.push([name,separated]);
}
assert.deepEqual([idx,bins,work,seen,nctrl],[36,12232,783360,1260,420]);
assert.deepEqual(groups,model.separated);
for(const line of get('SHA256SUMS').toString().trimEnd().split('\n')){
  const [digest,label]=line.split('  ');
  assert(/^[a-zA-Z0-9_.-]+$/.test(label)&&!label.includes('..'));
  assert.equal(crypto.createHash('sha256').update(get(label)).digest('hex'),digest);
}
console.log('R57 exact endpoint comparisons',seen,'counter controls',nctrl,'small tests',small());

const cal=read('../r56/calibration'), residues=[0,0,0,0], diff=[];
let residual=0,off=0,outside=0,abs=0;
for(const v of cal.bins){
  assert(v[3]%4===0 && !!v[3]===!!v[9]);
  if(v[3])residues[v[9]%4]++;
  diff.push(v[3]-v[9]);
  abs+=Math.abs(v[3]-v[9]); off+=Number(v[3]!==v[9]);outside+=Number(v[9]%4!==0);
  residual+=Math.min(v[9]%4,(4-v[9]%4)%4);
}
function sub(v){
  let low=0,high=0;
  for(let i=0;i<v.length;i++){
    let s=0;
    for(let j=i;j<v.length;j++){
      s+=v[j];low=Math.min(s,low);high=Math.max(s,high)
    }
  }
  const r=Math.max(high,-low);return [total(v),r,Math.max(0,Math.ceil((r-510)/2))];
}
assert.deepEqual([residues,abs,off,outside,residual,sub(diff)],[[72,68,69,74],8132,278,211,280,[-564,983,237]]);
let blocks=[];
for(let i=0;i<diff.length;){
  const first=i,active=cal.bins[i][9]>0;
  while(i<diff.length && (cal.bins[i][9]>0)===active)i++;
  if(active)blocks.push([first,i,...sub(diff.slice(first,i))]);
}
assert.deepEqual(blocks,[[1,157,-199,618,54],[171,274,-234,473,0],[290,314,-131,359,0]]);
console.log('R56 grid lower bound and counterexample checked.');

let clear=0,low=0;
for(const row of model.rows.filter(z=>z.tag==='fp4')){
  const [a,b]=row.periods,[l0,h0]=a.limits[1],[l1,h1]=b.limits[1];
  const budget=x=>3352000n*BigInt(x.edges[1]-x.edges[0]);
  if(BigInt(l0)*32768n>=budget(a))clear++;
  if(BigInt(h1)*32768n<budget(b))low++;
  assert(BigInt(h1)*BigInt(a.active)*400n<BigInt(l0)*BigInt(b.active)*319n);
  if(row.metric==='eligible'){
    assert(BigInt(a.counter)*BigInt(l1)<=BigInt(b.counter)*BigInt(h0));
    assert(BigInt(b.counter)*BigInt(l0)<=BigInt(a.counter)*BigInt(h1));
  }
  if(row.metric==='pipe')assert(BigInt(b.counter)*BigInt(l0)*25n>31n*BigInt(a.counter)*BigInt(h1));
}
assert.deepEqual([clear,low],[7,9]);
