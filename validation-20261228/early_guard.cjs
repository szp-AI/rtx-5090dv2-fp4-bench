'use strict';
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),crypto=require('node:crypto');
const a=require('node:assert/strict');
const dir=fs.existsSync(path.join(__dirname,'schedule_effect.cjs'))?__dirname:path.resolve(__dirname,'../public');
const source=require(path.join(dir,'schedule_effect.cjs'));
const thresholds=[0,16,32,64,1024,4096,8192,16000,24000,32000,37104,37105];
const rates=[0,1,2,5,10],num=(x,y)=>x-y;
function getMinPad(lower,upper,r){
  const fits=k=>(100-r)*lower-200*k<=(100+r)*upper+200*k;
  let left=-1,right=1;
  while(!fits(right))right*=2;
  while(right-left>1){let p=Math.floor((left+right)/2);if(fits(p))right=p;else left=p;}
  return right;
}
const offsetMax=1240821;
function startPeak(){return [[0n,1n,Infinity,0],[0n,1n,Infinity,0],[0n,1n,Infinity,0]];}
function checkBlock(peaks,row,block,items){
  let A=0,B=Infinity;
  for(const [x,s,e,y] of items){A=Math.max(A,e-s);B=Math.min(B,y-x);}
  function record(index,n,d){
    let [hn,hd,r,id]=peaks[index];
    const ratio=n*hd-d*hn;
    if(ratio>0n||(ratio===0n&&n>0n&&(row<r||(row===r&&block<id))))peaks[index]=[n,d,row,block];
  }
  record(0,BigInt(A-B),BigInt(A+B));
  const D=BigInt(A),factor=987n*D;
  // Work directly in transformed time. Each endpoint below has denominator 1000*step.
  const limits=items.map(([x,s,e,y])=>{
    const L=e-s,U=y-x;
    const step=BigInt(Math.min(A,U));
    a(987n*step<=factor&&factor<=1013n*step);
    const p=factor*BigInt(x),q=factor*BigInt(s);
    const r=factor*BigInt(e)-factor*step,t=factor*BigInt(y)-factor*step;
    const lo=p>r?p:r,hi=q<t?q:t;
    a(lo<=hi);
    return {step,lo,hi,x:BigInt(x),s:BigInt(s),U:BigInt(U),L:BigInt(L)};
  });
  for(const i of limits)for(const j of limits){
    // Strict lower bounds and explicit upper bounds checked for every ordered pair.
    record(1,D*(i.x*j.L-j.s*i.U),2n*i.U*j.L);
    const diff=i.lo*j.step-j.hi*i.step;
    a(diff<=2000n*BigInt(offsetMax)*i.step*j.step);
    record(2,diff,2n*987n*i.step*j.step);
  }
}
function compact(rec){
  return rec.map(([n,d,r,k])=>{
    let x=n,y=d;
    while(y!==0n){const t=x%y;x=y;y=t;}
    a(n>0n&&n/x<=BigInt(Number.MAX_SAFE_INTEGER)&&d/x<=BigInt(Number.MAX_SAFE_INTEGER));
    return [[Number(n/x),Number(d/x)],r,k];
  });
}
function alarms(m,w,peaks,row){
  const packed=zlib.inflateSync(Buffer.from(m.data,'base64'));
  const n=8160/w;
  a.equal(m.size,n+8160*32);a.equal(m.size,packed.length);
  a.equal(m.split,0);a.equal(m.unresolved,0);
  a.equal(m.sha,crypto.createHash('sha256').update(packed).digest('hex'));
  const raw=Buffer.alloc(8160*16);
  for(let pos=0;pos<16;pos++)for(let i=0;i<8160;i++)raw[16*i+pos]=packed[n+pos*8160+i];
  const data=Array.from({length:170},()=>[]);
  const spread=[],lo=[],hi=[];
  for(let block=0;block<n;block++){
    let p=Infinity,q=Infinity,s=0,t=0,L=0,H=Infinity;
    const list=[];
    for(let i=block*w;i<(block+1)*w;i++){
      const x=raw.readUInt32LE(16*i),y=raw.readUInt32LE(16*i+4);
      const z=raw.readUInt32LE(16*i+8),v=raw.readUInt32LE(16*i+12);
      a(x<=y&&y<z&&z<=v);
      p=Math.min(p,x);q=Math.min(q,y);s=Math.max(s,z);t=Math.max(t,v);
      list.push([x,y,z,v]);lo.push(z);hi.push(v);L=Math.max(L,z-y);H=Math.min(H,v-x);
    }
    if(peaks)checkBlock(peaks,row,block,list);
    spread.push([L,H]);data[packed[block]].push([p,q,s,t]);
  }
  const cap=12/w;
  let admit=Infinity;
  const first=[null,null];
  for(const local of data){
    a(local.length>cap);
    for(let k=0;k<2;k++){
      // The maximum number covered can only increase when a new interval begins.
      const starts=local.map(v=>v[k]).sort(num),ends=local.map(v=>v[3-k]).sort(num);
      if(k===0)admit=Math.min(admit,starts[cap]);
      for(let j=cap;j<starts.length;j++){
        if(ends[j-cap]>starts[j]){first[k]=Math.min(first[k]??Infinity,starts[j]);break;}
      }
    }
  }
  lo.sort(num);hi.sort(num);a.equal(hi.at(-1),m.span_ns);
  return {spread,lo,hi,admit,first};
}
function scan(data){
  const tags=['b2','b4','t2','t4'];
  const group=new Map(),calibration={},peaks={b2:startPeak(),b4:startPeak()};
  for(const tag of tags){
    let w=Number(tag[1]);
    a.equal(data.probe_capacity.paired[w]*w,12);
    const rec={cases:0,blocks:0,grid:rates.map(r=>[r,0,thresholds.map(()=>0),thresholds.map(()=>0)]),fail:[]};
    for(let i=599;i>=24;i--){
      let r=data.rows[i];if(r.tag!==tag)continue;
      a.equal(r.phase,'measure');a.equal(r.warps,w);a.equal(r.mode,tag[0]==='b'?3:2);
      const {spread,lo,hi,admit,first}=alarms(r.markers,w,peaks[tag],i);
      const key=tag+'/'+r.index;
      if(!group.has(key))group.set(key,[]);
      group.get(key).push({tag,index:r.index,row:i,slow:r.wall_ns>127000000,admit,first,lo,hi});
      if(tag[0]!=='b')continue;
      rec.cases++;rec.blocks+=spread.length;
      for(const item of rec.grid){
        const rate=item[0];
        let top=0;
        for(const [min,max] of spread){
          const margin=100*(min-max)-rate*(min+max);
          if(margin<=0)continue;
          const p=getMinPad(min,max,rate);
          top=Math.max(top,p);
          for(let j=0;j<thresholds.length&&400*thresholds[j]<margin;j++)item[2][j]++;
          if(rate===1&&margin>12800)rec.fail.push([i,min,max,p]);
        }
        if(top>item[1])item[1]=top;
        thresholds.forEach((p,j)=>{if(top>p)item[3][j]++;});
      }
    }
    rec.fail.sort((x,y)=>x[0]-y[0]||x[1]-y[1]||x[2]-y[2]);
    if(tag[0]==='b')calibration[tag]=rec;
  }
  const rows=[];
  for(const items of group.values()){
    a.equal(items.length,8);
    for(const target of items){
      const {lo,hi,...info}=target,peers=items.filter(v=>v!==target);
      const x=info.exit=lo[0],limit=Math.min(info.admit,x);
      const rank=k=>Math.max(...peers.map(b=>b.hi[k]));
      // Each peer must have at least K late endpoints before the limit.
      function count(r,t){
        let total=8160;
        for(const peer of peers){
          let k=0;
          for(const v of peer.hi){
            if((100+r)*v+400*t>=(100-r)*limit)break;
            k++;
          }
          total=Math.min(total,k);
        }
        return [total,(100-r)*limit-200*t,(100+r)*rank(0)+200*t,(100+r)*rank(679)+200*t];
      }
      info.plain=count(0,0);info.wide=count(1,32);info.before=null;
      const limit0=987*limit-2000*offsetMax;
      let count0=0;
      while(count0<8160&&1013*rank(count0)+2000*offsetMax<limit0)count0++;
      info.offset=[count0,limit0,1013*rank(679)+2000*offsetMax];
      let frontier=info.first[0];
      if(frontier!==null){
        let n=0,late=0,maxDelay=0;
        while(n<hi.length&&hi[n]<frontier){
          const gap=lo[n]-rank(n);
          if(gap>0){late++;maxDelay=Math.max(maxDelay,gap);}
          n++;
        }
        // Merge all seven peer timelines and the target timeline without constructing a reference CDF.
        const track=[lo,...peers.map(b=>b.hi)],positions=track.map(()=>0);
        let maxLead=0,at=0,mine=0,other=0;
        while(true){
          let t=Infinity;
          for(let j=0;j<8;j++)t=Math.min(t,track[j][positions[j]]??Infinity);
          if(t>=frontier)break;
          for(let j=0;j<8;j++)while(track[j][positions[j]]===t)positions[j]++;
          const least=Math.min(...positions.slice(1));
          if(least-positions[0]>maxLead){
            maxLead=least-positions[0];mine=positions[0];other=least;at=t;
          }
        }
        info.before=[n,late,maxDelay,maxLead,at,mine,other];
      }
      rows.push(info);
    }
  }
  a.equal(rows.length,192);
  const profile={b2:compact(peaks.b2),b4:compact(peaks.b4)};
  for(const v of Object.values(profile))a.deepEqual(v[1][0],v[2][0]);
  const [u,v]=peaks.b2[1];a(987n*u>1000n*v*BigInt(offsetMax-1));
  return {envelope:{peaks:profile,rate_milli:13,intercept_ns:offsetMax},calibration,rows:rows.sort((x,y)=>x.row-y.row)};
}
const q=JSON.parse(fs.readFileSync(path.join(__dirname,'early_guard.json')));
a.equal(q.reference,680);a.equal(q.device,false);a.deepEqual(q.thresholds,thresholds);
for(const x of Object.values(q.calibration)){
  a.equal(x.cases,48);
  a.equal(x.fail.length,x.grid[1][2][2]);
  for(const [i,lo,hi,p] of x.fail)a.equal(getMinPad(lo,hi,1),p);
}
a.equal(q.rows.filter(r=>r.wide[0]>=680).length,1);
a.equal(q.rows.find(r=>r.wide[0]>=680).row,305);
if(process.argv.length===3){
  const [data,rev]=source.fromRelease(process.argv[2]);
  a.equal(q.source,rev.source);a(data.complete&&data.rows.length===600);
  const z=scan(data);
  a.deepEqual(z.calibration,q.calibration);a.deepEqual(z.envelope,q.envelope);a.deepEqual(z.rows,q.rows);
  console.log('Recomputed all 192 rows, block radii, and simultaneous rank leads.');
}else{a.equal(process.argv.length,2);console.log('Summary only');}
