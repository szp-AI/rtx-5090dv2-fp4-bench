'use strict';
// Reverse allocation by decreasing release time, latest available bin first.
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict'),
      z=require('node:zlib'),crypto=require('node:crypto');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r108'))?'..':'../release');
const read=k=>fs.readFileSync(path.join(root,k));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const norm=v=>Array.isArray(v)?v.map(norm):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,norm(v[k])])):v;
const enc=v=>JSON.stringify(norm(v));
const unpack=b=>JSON.parse(z.gunzipSync(b,{maxOutputLength:256*2**20}));
const sum=a=>a.reduce((s,x)=>s+x,0);
const parent='08dfefbbfe8d6b6b816b7ae94f7fdca0f4e29a6ee539fd939726ebeccda28841';
const prior='4796013704d116eb441b8f6b32b885bd5958770a400c1ce4a114e577c9b49821';
for(const [n,pin] of [[108,parent],[75,prior]]){
   const index=read('r'+n+'/SHA256SUMS');ok.equal(sha(index),pin);
   for(const line of index.toString().trim().split('\n')){
     const [digest,k]=line.split('  ');ok.equal(path.basename(k),k);ok.equal(sha(read('r'+n+'/'+k)),digest);
   }
}
const baseline=require(path.join(root,'r108/check108.cjs'));
const archive=require(path.join(root,'r75/archive75.cjs'));
const warps=8160,unit=1048576,sensitivity_ns=[0,32,64,128,1024,32768,131072];
function solve(jobs,edges,values,u){
   ok(Number.isSafeInteger(u)&&u>0&&jobs.length>0&&values.length+1===edges.length&&values.length>0);
   ok(jobs.every(q=>q.length===2&&q.every(Number.isSafeInteger)&&q[0]<q[1]));
   ok(edges.every((x,i)=>Number.isSafeInteger(x)&&(!i||x>edges[i-1])));
   ok(values.every(x=>Number.isSafeInteger(x)&&x>=0)&&sum(values)===u*jobs.length);
   const order=jobs.map(q=>q.slice()).sort((a,b)=>b[0]-a[0]||a[1]-b[1]);
   const limits=jobs.map(x=>x[1]).sort((a,b)=>a-b);
   let left=-Infinity,right=Infinity,seen=0;
   for(let [i,x] of edges.entries()){
      if(seen<jobs.length*u)left=Math.max(left,x-limits[Math.floor(seen/u)]);
      if(seen>0)right=Math.min(right,x-order[jobs.length-Math.ceil(seen/u)][0]);
      if(i<values.length)seen+=values[i];
   }
   // Coalesce identical pairs of endpoints.
   const groups=[];
   for(const [l,h] of order){
      if(groups.length&&groups.at(-1)[0]===l&&groups.at(-1)[1]===h)groups.at(-1)[2]+=u;
      else groups.push([l,h,u]);
   }
   function feasible(rshift,lshift){
     const cap=values.slice(),prev=[0];
     for(let j=1;j<=cap.length;j++)prev[j]=cap[j-1]?j:prev[j-1];
     function find(j){
        while(prev[j]!==j){prev[j]=prev[prev[j]];j=prev[j]}
        return j;
     }
     for(let [a,b,w] of groups){
        let l=0,r=cap.length;
        while(l<r){
           const m=(l+r)>>1;
           if(edges[m]<=b+rshift)l=m+1;else r=m;
        }
        let k=find(l);
        while(w>0){
           if(!k||edges[k]<a+lshift)return false;
           const t=Math.min(w,cap[k-1]);
           w-=t;cap[k-1]-=t;
           if(!cap[k-1]){prev[k]=find(k-1);k=prev[k]}
        }
     }
     return true;
   }
   const open_ns=[],stack=[[left,right]];
   while(stack.length){
     const [l,h]=stack.pop();
     if(l>=h)continue;
     if(feasible(l,h)){
       const t=open_ns.at(-1);
       if(t&&t[1]===l&&feasible(l-1,l+1))t[1]=h;
       else open_ns.push([l,h]);
     }else if(h-l>1&&feasible(h-1,l+1)){
       const m=l+Math.ceil((h-l)/2);
       stack.push([m,h],[l,m]);
     }
   }
   return {prefix_ns:[left,right],open_ns,width_ns:sum(open_ns.map(([l,h])=>h-l))};
}
function decode(record,w){
   const packed=Buffer.from(record.data,'base64'),n=warps/w;
   const size=warps*32+n,inner=z.inflateSync(packed,{maxOutputLength:size,info:true});
   const b=inner.buffer;
   ok.equal(inner.engine.bytesWritten,packed.length);ok.equal(b.length,size);ok.equal(sha(b),record.sha);
   function clock(j,i){
     let count=0;
     for(let t=3;t>=0;t--)count=count*256+b[n+(4*i+t)*warps+j];
     return count;
   }
   const m=[],parts=[[],[]];
   for(let q of [0,2]){
      let t=Infinity,c=Infinity;
      const below=sensitivity_ns.map(x=>0),paired_signs=Array(9).fill(0);
      for(let j=0;j<warps;j+=w){
        let latest=-Infinity,first=Infinity,x=-Infinity,y=Infinity;
        for(let i=j;i<j+w;i++){
           const a=clock(i,q),d=clock(i,q+1);
           latest=Math.max(latest,a);first=Math.min(first,d);
           x=Math.max(x,clock(i,q+4));y=Math.min(y,clock(i,q+5));
           if(q===0){parts[0].push([a,clock(i,3)]);parts[1].push([d,clock(i,2)])}
        }
        const g=first-latest,e=y-x;
        t=Math.min(t,g);
        for(let k=0;k<below.length;k++)if(-g>sensitivity_ns[k])below[k]++;
        if(b[j/w]!==255){
           c=Math.min(c,e);
           paired_signs[4+Math.sign(g)*3+Math.sign(e)]++;
        }
      }
      m.push({min_ns:t,below,min_cycles:Number.isFinite(c)?c:null,paired_signs});
   }
   return {parts,m};
}
const issue=v=>v.some(x=>x.min_ns < -32);
function history(){
   const buf=archive.run(),a=unpack(buf),s=JSON.parse(read('r75/images75.json')),b=s.proof,by_tag={};
   const indices={image:s.images.paired.image,globaltimer:b.locations.SR_GLOBALTIMERLO,barriers:b.locations['BAR.SYNC'],
                  loop_bounds:b.loops.map(t=>[t.start,t.end,t.mma])};
   ok.deepEqual([indices.globaltimer,indices.barriers,indices.loop_bounds],[[848,944,12016,12112],
                [928,1456,12096,12448],[[2752,6960,256],[7104,7472,16]]]);
   for(let tag of ['t2','t4','b2','b4']){
      const w=Number(tag[1]),rows=a.rows.filter(x=>x.phase==='measure'&&x.tag===tag);
      const v=rows.map(x=>decode(x.markers,w).m);ok.equal(v.length,48);
      const step=j=>{
         const q=v.map(x=>x[j]),f=q.map(r=>r.min_cycles).filter(k=>k!==null);
         return {min_ns:Math.min(...q.map(z=>z.min_ns)),min_cycles:f.length?Math.min(...f):null,
             affected_blocks:sensitivity_ns.map((x,i)=>sum(q.map(z=>z.below[i]))),
             affected_launches:sensitivity_ns.map(x=>q.filter(z=>z.min_ns < -x).length),
             paired_signs:Array.from({length:9},(_,i)=>sum(q.map(z=>z.paired_signs[i])))};
      };
      by_tag[tag]={launches:rows.length,blocks:rows.length*warps/w,either:v.filter(issue).length,
             both:v.filter(x=>x.every(z=>z.min_ns < -32)).length,per_launch_sha256:sha(enc(v)),entry:step(0),exit:step(1)};
   }
   const out={parent:prior,source:sha(buf),hardware_capture:true,device_run:false,sensitivity_ns,static:indices,by_tag};
   ok.equal(enc(out)+'\n',fs.readFileSync(path.join(__dirname,'history110.json'),'utf8'));
   return Object.fromEntries(Object.entries(by_tag).map(([k,t])=>[k,[t.either,t.exit.affected_blocks[1],t.exit.min_ns]]));
}
function replay(blob,j,fixture=false){
   baseline.assess(blob,j.legacy,j.revised,fixture);
   const d=unpack(blob),checks=[],by_tag={};
   for(let [ordinal,row] of d.rows.entries()){
      if(row.markers===null)continue;
      const {parts,m}=decode(row.markers,2);
      const reversal=row.tag==='b2'?issue(m):null;
      const t={ordinal,tag:row.tag,phase:row.phase,margins:m,reversal,shifts:null,prior:null,joint_eligible:null};
      if(row.phase==='pm'){
        const i=(ordinal-9)/3,q=d.profiles[i],edges=[0];
        const exact=q.grid.map(([dt,e,a,v])=>{edges.push(edges.at(-1)+dt);return v});
        const [outer,inner]=parts.map(v=>solve(v,edges,exact,unit));
        ok.deepEqual(outer.prefix_ns,j.legacy.series[i].alignment.open_ns);
        for(let [x,y] of inner.open_ns)ok(outer.open_ns.some(([a,b])=>a<=x&&b>=y));
        t.prior=j.revised.checks[i].marker_usable;
        t.shifts={outer,inner};
        t.joint_eligible=t.prior&&!reversal&&inner.width_ns>0;
      }
      checks.push(t);
   }
   ok.equal(checks.length,148);
   for(let tag of ['t2','b2']){
      const a=checks.filter(t=>t.tag===tag),b=a.filter(t=>t.phase==='pm');
      ok.equal(a.length,74);ok.equal(b.length,24);
      by_tag[tag]={marked:a.length,pm:b.length,reversals:tag==='t2'?null:a.filter(t=>t.reversal).length,
         pm_reversals:tag==='t2'?null:b.filter(t=>t.reversal).length,prior:b.filter(t=>t.prior).length,
         outer_empty:b.filter(t=>!t.shifts.outer.width_ns).length,inner_empty:b.filter(t=>!t.shifts.inner.width_ns).length,
         joint_eligible:b.filter(t=>t.joint_eligible).length};
   }
   const {preserved_events,timing_usable,permitted_pm,robust}=j.revised;
   ok.deepEqual({parent,source:sha(blob),sensitivity_ns,by_tag,checks,preserved_events,timing_usable,permitted_pm,robust,
          throughput:null,causality:false},j.result);
   return by_tag;
}
if(require.main===module){
   const [mode,arg]=process.argv.slice(2);
   if(mode==='--pipe'){
      const j=JSON.parse(fs.readFileSync(0));ok.equal(j.fixture,true);
      const b=Buffer.from(j.source,'base64');
      const report=replay(b,j,true);ok.throws(()=>replay(b,j));
      for(let [parts,edges,values,u,out] of j.small)ok.deepEqual(solve(parts,edges,values,u),out);
      console.log('Fixture only',j.small.length,report.b2,report.t2);
   }else if(mode==='--verify'){
      console.log('Device record',replay(fs.readFileSync(arg),JSON.parse(fs.readFileSync(0))));
   }else{
      ok.equal(mode,'--history');
      console.log('Historical launches, exit blocks, minimum margin',history());
   }
}
module.exports={solve,history,replay};
