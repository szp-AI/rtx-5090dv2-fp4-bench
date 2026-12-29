'use strict';
const fs=require('node:fs'),z=require('node:zlib'),ok=require('node:assert/strict'),hash=require('node:crypto');
const [path,summary]=process.argv.slice(2);
const data=fs.readFileSync(path),d=JSON.parse(z.gunzipSync(data)),expected=JSON.parse(fs.readFileSync(summary));
const code=hash.createHash('sha256').update(data).digest('hex');
ok.equal(expected.source_sha256,code);
require('./check.cjs').audit(d);
const same=d.rows.map(r=>({r,read:[]}));
let pre=0,post=0,capped=0,low=0;
for(let k=13;k<d.samples.length-2;k++){
 const s=d.samples[k];
 const hits=same.filter(({r})=>r.include_start<=s.start_ns&&s.sample_ns<=r.checked_ns);
 ok.equal(hits.length,1);const h=hits[0];h.read.push(s);
 if(s.sample_ns<=h.r.begin_ns)pre++;
 else if(h.r.end_ns<=s.start_ns)post++;
 else throw Error('inside timing');
 if(s.flags&4){capped++;low+=s.W<400}
}
ok.deepEqual([pre,post,pre+post,capped,low],[expected.before,expected.after,expected.primary,expected.software_flag,expected.flagged_below_400]);
const groups=new Map();
for(const [i,x] of same.entries()){
 if(x.r.phase!=='plain')continue;
 x.gap=x.r.begin_ns-same[i-1].r.end_ns;
 const key=x.r.index+'/'+(x.r.slot>>2);
 if(!groups.has(key))groups.set(key,[]);
 groups.get(key).push(x);
}
ok.equal(groups.size,expected.total_quartets);
const all=[...groups.values()],off=all.filter(q=>q.every(t=>!t.read.length));
ok.deepEqual(expected.quartet_inputs,off.map(g=>g[0].r.index));
ok.deepEqual(expected.quartet_slots,off.map(g=>g[0].r.slot>>2));
for(const [subset,report] of [[all,expected.plain],[off,expected.all_unpolled_quartets]]){
 if(!subset.length){ok.equal(report,null);continue}
 for(const key of ['q0','c8x64','p16t0321u32','xv32O3']){
   const items=subset.flat().filter(x=>x.r.tag===key),n=items.length;
   ok.equal(n,subset.length);
   const sum=fn=>items.reduce((s,x)=>s+fn(x),0);
   const polls=items.flatMap(x=>x.read);
   const wall=sum(x=>x.r.end_ns-x.r.begin_ns),event=sum(x=>x.r.event_ns),total=sum(x=>x.r.checked_ns-x.r.include_start);
   const guard=polls.reduce((s,q)=>s+q.sample_ns-q.start_ns,0),ops=70093866270720*n;
   const before=sum(x=>x.read.filter(y=>y.sample_ns<=x.r.begin_ns).length);
   ok.deepEqual(report[key],{count:n,reads:polls.length,capped:polls.filter(s=>s.flags&4).length,
        pre:before,post:polls.length-before,host_ns:total,wall_ns:wall,poll_ns:guard,other_ns:total-wall-guard,
        full_TOPS:ops/(total*1000),wall_TOPS:ops/(wall*1000),event_TOPS:ops/(event*1000),prior_gap_ns:sum(x=>x.gap)});
 }
}
ok.deepEqual([expected.causal_claim,expected.selection,expected.diagnostic_only,expected.outside_kernel_timing],[false,'post hoc',true,true]);
console.log(JSON.stringify({pre,post,capped,low,quartets:groups.size,unpolled:off.length}));
