'use strict';
// Rebuild measured strata with a single sweep over measurement endpoints.
// Derive trial membership from sequence lengths or the explicitly rotated order.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
const {audit}=require('./history_check.cjs');
const bytes=(folder,file)=>fs.readFileSync(path.join(folder,file));
const load=(dir,key)=>JSON.parse(z.gunzipSync(bytes(dir,key+'.json.gz')));
const ok=x=>Number.isSafeInteger(x)&&x>=0;
function schedule(mode){
  if(mode==='short')return Array.from({length:160},(_,j)=>j%10-2);
  const lengths=[],visited=new Set();
  for(let i=0;i<64;i++){
    if(visited.has(i))continue;
    let n=0,j=i;
    do{visited.add(j);n++;j=(j%32)*2+Number(j<32)}while(j!==i);
    lengths.push(n)
  }
  assert.equal(lengths.reduce((a,b)=>a+b),64);
  const out=[];
  for(const reverse of [false,true,false,true]){
    for(const k of (reverse?[...lengths].reverse():lengths)){
      out.push(...Array.from({length:15},(_,j)=>j-20));
      out.push(...Array.from({length:13*k},(_,j)=>j%13-5));
    }
  }
  assert.equal(out.length,3688);
  return out;
}
function validateTiming(d){
  const seq=d.rows,v=d.samples,cp=d.checkpoints;
  assert(d.complete===true&&cp.length===15+2*seq.length);
  let end=0,next=0,last=-1e12;
  for(const [k,[t,i]] of cp.entries()){
    assert(ok(t)&&t>=end);
    const due=k<=12||k>=cp.length-2||t-last>=205e6;
    assert.equal(i,due?next:-1);
    if(due){
      const s=v[next++];
      assert(t===s.start_ns&&s.sample_ns>t&&s.limit===400&&s.enforced===400&&s.C<63&&!(s.flags&232));
      assert(ok(s.delta_mJ)&&(next===1||v[next-2].delta_mJ<=s.delta_mJ));
      last=t;end=s.sample_ns;
    }else end=t;
  }
  assert.equal(next,v.length);
  let previous=cp[12][0];
  for(const [j,x] of seq.entries()){
    const {include_start:a,begin_ns:b,end_ns:c,checked_ns:e,event_ns:ev,wall_ns:wall}=x;
    assert([a,b,c,e,ev,wall].every(ok));
    const [t,k]=cp[13+2*j],[u,h]=cp[14+2*j];
    assert(previous<=a&&a<=t&&(k<0?t:v[k].sample_ns)<=b&&b<c&&c<=u&&(h<0?u:v[h].sample_ns)<=e&&e<=cp[15+2*j][0]);
    assert(wall===c-b&&wall<1400e6&&ev>0&&ev<1200e6&&ev*999<=1000*wall+1002000000);
    assert(x.boundaries&&x.errors===0&&x.words===x.count*4177920);
    previous=e;
  }
}
function derive(d,kind,tag){
  validateTiming(d);
  const cp=d.checkpoints,s=d.samples,rows=d.rows,positions=schedule(kind);
  const buckets=new Map(),full=[];
  assert.equal(rows.length,positions.length+4);
  let cursor=0,skips=0;
  for(let p=0;p<positions.length;p++){
    const j=p+4,v=rows[j],slot=positions[p],bit=Number(v.tag===tag);
    assert.equal(v.tag,bit?tag:'q0');
    assert.equal(v.count,4);assert.equal(v.phase,'paired');
    if(kind==='mirrored'){
      const half=Number(p>=1844),order=[1,2,4,7,3,8,6,5];
      assert.equal(v.index,order[(slot+3*v.side+32)%8]);
      const prev=slot>=0?rows.slice(j-5,j).map(x=>Number(x.tag===tag)).join(''):null;
      full.push([v.side,v.index,half,slot,bit,p,prev]);
    }else{
      const side=Number(p>=80),k=Math.floor((p%80)/10),index=side?8-k:k+1;
      assert.equal(v.index,index);assert.equal(v.side,side);
      const cycle=side?'11101000':'00010111';
      assert.equal(bit,+cycle[(index-1+slot+8)%8])
    }
    if(slot<0){skips++;continue}
    const b=v.begin_ns;
    while(cursor+1<s.length&&s[cursor+1].sample_ns<=b)cursor++;
    const state=s[cursor];
    assert(state.sample_ns<=b&&s[cursor+1].start_ns>=v.end_ns);
    const ids=cp.slice(12+2*j,15+2*j).map(x=>x[1]);
    const y=[v.index,v.side,bit,...ids.map(t=>Number(t>=0))],key=y.join('/');
    if(!buckets.has(key))buckets.set(key,[...y,...Array(9).fill(0)]);
    const out=buckets.get(key);
    out[6]++;out[7]+=v.wall_ns;out[8]+=v.event_ns;
    out[9]+=v.checked_ns-v.include_start;out[10]+=b-rows[j-1].end_ns;
    for(let q of ids.slice(0,2))if(q>=0)out[11]+=s[q].sample_ns-s[q].start_ns;
    out[12]+=Number((state.flags&4)!==0);out[13]=Math.max(out[13],state.C);out[14]+=state.clock;
  }
  if(kind==='mirrored')audit(full,'fp4');
  const cells=[...buckets.keys()].sort().map(k=>buckets.get(k));
  return {kind,tag,unscored:skips,cells}
}
function gain(doc,previous){
  const pairs=new Map();
  for(const x of doc.cells){
    if(previous!==null&&x[3]!==previous)continue;
    const key=[x[0],x[1],...x.slice(3,6)].join('/');
    if(!pairs.has(key))pairs.set(key,[[],[]]);
    pairs.get(key)[x[2]]=x.slice(6);
  }
  let n=0,a=0,b=0;
  for(const [u,v] of pairs.values()){
    if(!u.length||!v.length)continue;
    const h=Math.min(u[0],v[0]);
    n+=h;a+=h*u[1]/u[0];b+=h*v[1]/v[0];
  }
  return [n,n?Number((100*(a/b-1)).toFixed(8)):null]
}
if(require.main===module){
  const [base,later]=process.argv.slice(2);
  const summary=JSON.parse(bytes(__dirname,later?'stage_all.json':'stage_basic.json'));
  assert.equal(summary.schema,'launch-groups/monitor-alignment/1');
  const keys=['r61','eight','scale',...(later?['long_placebo','long_twelve','long_original']:[])];
  assert.deepEqual(Object.keys(summary.groups).sort(),[...keys].sort());
  for(const k of keys){
    const long=k.startsWith('long_'),q=summary.groups[k],raw=load(long?later:base,long?k.substring(5):k);
    const entry=derive(raw,long?'mirrored':'short',q.tag);
    assert.deepEqual(entry,q);
    console.log(k,...[null,1,0].map(t=>gain(q,t)));
    const warm=raw.rows.find(z=>z.phase==='warmup');
    assert(warm&&warm.wall_ns<95e6);
    const prev=warm.event_ns;warm.event_ns=100000000;
    assert.throws(()=>validateTiming(raw));warm.event_ns=prev;
  }
}
module.exports={validateTiming,derive,gain,schedule};

