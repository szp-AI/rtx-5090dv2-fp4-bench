'use strict';
const ok=require('node:assert/strict'),fs=require('node:fs'),z=require('node:zlib'),
     c=require('node:crypto'),path=require('node:path');
const dir=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r75'))?'../r75':'../release/r75');
const read=k=>fs.readFileSync(path.join(dir,k)),sha=b=>c.createHash('sha256').update(b).digest('hex');
const parent='4796013704d116eb441b8f6b32b885bd5958770a400c1ce4a114e577c9b49821';
const index=read('SHA256SUMS');ok.equal(sha(index),parent);
for(let s of index.toString().trim().split('\n')){
   const [h,f]=s.split('  ');ok.equal(path.basename(f),f);ok.equal(sha(read(f)),h);
}
const archive=require(path.join(dir,'archive75.cjs'));
const keys=['envelope','after_all_start','through_first_end','all','warp'];
const sum=a=>a.reduce((s,t)=>s+t,0);
const minimum=x=>{const a=x.filter(y=>y!==null);return a.length?Math.min(...a):null};
const norm=x=>Array.isArray(x)?x.map(norm):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,norm(x[k])])):x;
const enc=v=>JSON.stringify(norm(v));
function windows(rows,n){
   ok(Number.isSafeInteger(n)&&n>0&&rows.length);
   const edges=[];
   for(let [a,b] of rows){
      ok(Number.isSafeInteger(a)&&Number.isSafeInteger(b)&&a>=0&&a<b);
      edges.push(2*a+1,2*b);
   }
   // Ends precede starts. Record the duration of each constant count.
   let depth=0,peak=0,excess=0,last=0,first=null;
   for(let k of edges.sort((a,b)=>a-b)){
      const t=Math.floor(k/2);
      if(depth>n)excess+=(t-last)*(depth-n);
      depth+=k%2===0?-1:1;
      peak=Math.max(peak,depth);
      if(first===null&&depth>n)first=t;
      last=t;
   }
   ok.equal(depth,0);
   let stretch=0;
   if(peak>n){
      // Enumerate each possible earliest end. Require n+1 qualifying starts.
      for(let [,e] of rows){
         const starts=[];
         for(let [a,b] of rows)if(a<e&&b>=e)starts.push(a);
         if(starts.length>n)stretch=Math.max(stretch,e-starts.sort((a,b)=>a-b)[n]);
      }
   }
   ok.equal(stretch>0,peak>n);
   return [peak,stretch,excess,first];
}
function returns(items,n){
   const w=items[0].length,limit=n*w,anchors=new Set(),starts=[],ends=[],full=[];
   for(let x of items){
      ok.equal(x.length,w);
      let first=Math.min(...x.map(t=>t[0])),last=Math.max(...x.map(t=>t[1]));
      anchors.add(first);
      for(let [,e] of x){starts.push(first);ends.push(e);full.push(last)}
   }
   const pressure=[];
   let peak=0,missing=0,fail=0;
   for(let t of anchors){
      let width=0,active=0;
      for(let i=0;i<starts.length;i++)if(starts[i]<=t){
         if(full[i]>t)width++;
         if(ends[i]>t)active++;
      }
      peak=Math.max(active,peak);missing=Math.max(missing,width-limit);
      if(width>limit)pressure.push(t);
      if(active>limit)fail++;
   }
   if(fail)return [peak,missing,pressure.length,fail,null,null];
   if(!pressure.length)return [peak,0,0,0,null,0];
   // Evaluate every pressure point for a trial return model, then bisect.
   function enough(d,late){
      for(let t of pressure){
         let occupied=0;
         for(let i=0;i<starts.length;i++){
            let e=late?Math.min(ends[i]+d,full[i]):Math.max(ends[i],full[i]-d);
            if(starts[i]<=t&&e>t)occupied++;
         }
         if(occupied>limit)return false;
      }
      return true;
   }
   function boundary(late){
      let l=0,h=Math.max(...full);
      ok(enough(l,late)===late&&enough(h,late)!==late);
      while(h-l>1){
         const m=Math.floor((h+l)/2);
         if(enough(m,late)===late)l=m;else h=m;
      }
      return late?l:h;
   }
   return [peak,missing,pressure.length,0,boundary(true),boundary(false)];
}
function describe(blocks,n){
   const x=[[],[],[],[],[]],w=blocks[0].length;
   for(let v of blocks){
      const u=v.map(t=>t[0]),z=v.map(t=>t[1]);
      if(Math.max(...u)>=Math.min(...z))throw new RangeError('common warp window');
      x[0].push([Math.min(...u),Math.max(...z)]);
      x[1].push([Math.max(...u),Math.max(...z)]);
      x[2].push([Math.min(...u),Math.min(...z)]);
      x[3].push([Math.max(...u),Math.min(...z)]);
      x[4].push(...v);
   }
   return [x.map((r,i)=>windows(r,i===4?w*n:n)),returns(blocks,n)];
}
function flex(a){
   const fail=sum(a.map(t=>t[3]));
   return {peak:Math.max(...a.map(t=>t[0])),missing:Math.max(...a.map(t=>t[1])),pressure_starts:sum(a.map(t=>t[2])),
      infeasible_starts:fail,latest_grace_ns:fail?null:minimum(a.map(t=>t[4])),earliest_required_ns:fail?null:Math.max(...a.map(t=>t[5]))};
}
function row(groups){
   const metrics={};
   for(let [i,name] of keys.entries()){
      const v=groups.map(t=>t[0][i]);
      metrics[name]={peak:Math.max(...v.map(t=>t[0])),groups_above:v.filter(t=>t[3]!==null).length,
         longest_ns:Math.max(...v.map(t=>t[1])),excess_slot_ns:sum(v.map(t=>t[2])),first_ns:minimum(v.map(t=>t[3]))};
   }
   return {metrics,simultaneous_start:flex(groups.map(t=>t[1]))};
}
function measure(marker,w,cap){
   const prefix=8160/w,n=prefix+32*8160,units=new Map();
   const raw=z.inflateSync(Buffer.from(marker.data,'base64'),{maxOutputLength:n});
   ok.equal(raw.length,n);ok.equal(sha(raw),marker.sha);
   const word=(i,k)=>{
      const j=prefix+i+4*k*8160;
      return raw[j]+256*raw[j+8160]+65536*raw[j+16320]+16777216*raw[j+24480];
   };
   let minimum_inner_ns=Infinity,first_exit_ns=Infinity;
   for(let i=0;i<prefix;i++){
      const key=raw[i];if(key===255)return null;
      ok(key<170&&key<=units.size);
      if(!units.has(key))units.set(key,[]);
      const x=[];
      for(let v=i*w;v<(i+1)*w;v++){
         const a=word(v,0),b=word(v,1),y=word(v,2),s=word(v,3);
         ok(a<=b&&b<y&&y<=s);
         minimum_inner_ns=Math.min(minimum_inner_ns,y-b);
         first_exit_ns=Math.min(first_exit_ns,y);
         x.push([a,b,y,s]);
      }
      units.get(key).push(x);
   }
   const v=Array.from(units.values()),u={labeled_groups:v.length,unbalanced:v.some(x=>170*x.length>prefix),minimum_inner_ns,first_exit_ns};
   for(let [j,k] of ['outer','inner'].entries()){
      const stats=v.map(a=>describe(a.map(b=>b.map(t=>[t[j],t[3-j]])),cap));
      u[k]=row(stats);
      if(minimum_inner_ns<=u[k].metrics.envelope.longest_ns)throw new RangeError('contraction preserves order');
   }
   return u;
}
function combine(items,k){
   const metrics={},slow=[0,0,0,0],uneven=[0,0,0,0],conflicts=[],fs=[];
   for(let t of items){
      const h=t[k].metrics.envelope,x=t[k].simultaneous_start;
      for(let key of keys){
         const p=t[k].metrics[key],a=metrics[key]??={peak:0,groups_above:0,launches_above:0,longest_ns:0,excess_slot_ns:0};
         a.peak=Math.max(a.peak,p.peak);a.groups_above+=p.groups_above;
         a.launches_above+=Number(p.longest_ns>0);
         a.longest_ns=Math.max(a.longest_ns,p.longest_ns);a.excess_slot_ns+=p.excess_slot_ns;
      }
      const offset=h.longest_ns?2:0;
      slow[offset+Number(t.wall_ns>127e6)]++;uneven[offset+Number(t.unbalanced)]++;
      if(offset)conflicts.push([t.ordinal,h.peak,h.groups_above,h.longest_ns,h.excess_slot_ns,
            h.first_ns-t.first_exit_ns,x.latest_grace_ns,x.earliest_required_ns]);
      fs.push([x.peak,x.missing,x.pressure_starts,x.infeasible_starts,x.latest_grace_ns,x.earliest_required_ns]);
   }
   return {metrics,slow,uneven,conflicts,simultaneous_start:flex(fs),earliest_after_exit_ns:minimum(conflicts.map(t=>t[5]))};
}
function replay(){
   const b=archive.run(),d=JSON.parse(z.gunzipSync(b)),caps=d.probe_capacity.paired,by_tag={},examples=[];
   ok.deepEqual([caps,d.complete,d.rows.length],[{'2':6,'4':3},true,600]);
   for(let tag of ['t2','t4','b2','b4']){
      const w=Number(tag[1]),cap=caps[w],items=[];
      for(let [i,r] of d.rows.entries()){
         if(r.phase!=='measure'||tag!==r.tag)continue;
         ok.deepEqual([w,r.mode],[r.warps,r.tag[0]==='b'?3:2]);
         const a=measure(r.markers,w,cap);ok(a&&a.labeled_groups===170);
         Object.assign(a,{ordinal:i,wall_ns:r.wall_ns,tag});items.push(a);
         if(i===254||i===305)examples.push(a);
      }
      ok.equal(items.length,48);
      by_tag[tag]={rows:items.length,groups:items.length*170,blocks_per_SM:cap,warps_per_block:w,
         min_inner_ns:Math.min(...items.map(t=>t.minimum_inner_ns)),records_sha256:sha(enc(items)),
         outer:combine(items,'outer'),inner:combine(items,'inner')};
   }
   const out={source:sha(b),parent,by_tag,examples,warps:1566720,official_occupancy_trace:false,additional_device_runs:0,performance_claim:null};
   const filename=path.join(__dirname,'overlap111.json'),raw=fs.readFileSync(filename);
   ok.deepEqual(out,JSON.parse(raw));
   ok.equal(enc(out)+'\n',raw.toString());
   console.log('All anonymous marker intervals',out.warps,sha(raw));
}
if(require.main===module){
   if(process.argv[2]==='--pipe'){
      const v=JSON.parse(fs.readFileSync(0));
      for(let [x,k,want] of v.intervals)ok.deepEqual(windows(x,k),want);
      for(let [x,k,want] of v.blocks)ok.deepEqual(describe(x,k),want);
      console.log('Independent endpoint and return models',v.intervals.length,v.blocks.length);
   }else replay();
}
module.exports={describe,measure,combine,replay};
