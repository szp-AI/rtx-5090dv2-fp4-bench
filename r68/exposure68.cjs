'use strict';
/* Offline. Inputs are the exact already released captures. */
const fs=require('node:fs'),z=require('node:zlib'),path=require('node:path');
const sha=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const ok=require('node:assert/strict');
const root=fs.existsSync(path.join(__dirname,'../r64'))?path.join(__dirname,'..'):path.join(__dirname,'../release');
const sources=[
 ['screen','r64/measured','holdout',['c8x64','q0_repeat'],'4112a6ef1c91aa4970b382508b8e0b96deed1e7cf314cc0d6b1c5342982a919d'],
 ['paired','r64/paired','paired',['c8x64'],'c576c7ba3f18ced38a7328d77d67f83370794763324961a351c3ee8659fc0b99'],
 ['panel12','r64/panel12','holdout',['p16t0321u32'],'e7af0676c8344fffb0fef0258efa824c0d0d3d6bf1afe9e4cc1b9cf6b325e573'],
 ['panel24','r64/panel24','holdout',['xv32O3'],'283548b867bfe1a891a94f0ff1be13b697393686e94f06ad199a4ed429d08e47'],
 ['counter','r65/capture','plain',['c8x64','p16t0321u32','xv32O3'],'5097b6a87f9207c34cb76446c5610d157c88c1980c410434d5cdefd69fe5163c'],
 ['combined','r67/capture67','measure',['single','grid','loop'],'35ebd7a4f6e5d70b3b4f6f292cfc4dac636a6ba715f2c2e070b3563564e21472']];
function source(item){
 let filename=path.join(root,item[1]+'.json.gz');
 if(item[0]==='combined'&&!fs.existsSync(filename))filename=path.join(__dirname,'../grid67/capture67.json.gz');
 const buf=fs.readFileSync(filename);
 ok.equal(sha(buf),item[4]);
 return JSON.parse(z.gunzipSync(buf));
}
function sum(list){return list.reduce((x,y)=>x+y,0);}
function quad(list){
 if(!list.length)return null;
 const a=[...list].sort((a,b)=>a-b),n=a.length;
 ok(a.every(Number.isSafeInteger)&&Number.isSafeInteger(sum(a)));
 return [n,a[0],a[(n-1)>>1]+a[n>>1],a[n-1],sum(a)];
}
function readings(xs){
 const flagged=xs.filter(s=>s.flags&4),below=s=>s.W<400;
 return {n:xs.length,bit4:flagged.length,below400:xs.filter(below).length,
    both:flagged.filter(below).length,mW:quad(xs.map(s=>Math.round(s.W*1000))),
    clock:quad(xs.map(s=>s.clock)),temp:quad(xs.map(s=>s.C))};
}
function align(d){
 const {rows:r,samples:m,checkpoints:c}=d;
 ok.equal(c.length,r.length*2+15);
 let cursor=0,last=-1,prior=-1;
 const t=r.map((row,i)=>{
   ok(row.boundaries&&row.errors===0&&row.begin_ns-row.include_start>0&&row.checked_ns>row.end_ns);
   ok.equal(row.wall_ns,row.end_ns-row.begin_ns);ok(row.wall_ns>0&&row.event_ns>0);
   if(i)ok(r[i-1].checked_ns<row.include_start);
   return {...row,pre:[],post:[],gap:i?row.begin_ns-r[i-1].end_ns:null,
          checked:row.checked_ns-row.include_start};
 });
 for(let j=0;j<c.length;j++){
   const [when,k]=c[j];ok(Number.isSafeInteger(when)&&when>=prior);
   const force=j<13||j>=c.length-2;
   const due=force||when-last>=205000000;
   ok.equal(k,due?cursor:-1);
   let done=when;
   if(due){
     const s=m[cursor++];
     ok.equal(s.start_ns,when);done=s.sample_ns;
     ok(s.start_ns<=s.e0_ns&&s.e0_ns<=s.e1_ns&&s.e1_ns<=done);
     ok(s.enforced===400&&s.limit===400&&s.C<63&&s.W>0&&s.W<2000&&!(s.flags&232));
     last=when;
   }
   if(!force){
     const row=t[(j-13)>>1],post=(j-13)%2;
     ok(post?row.end_ns<=when&&done<=row.checked_ns:row.include_start<=when&&done<=row.begin_ns);
     if(due)row[post?'post':'pre'].push(m[k]);
   }
   prior=done;
 }
 ok.equal(cursor,m.length);
 const inner=m.slice(13,-2);
 ok.deepEqual(t.flatMap(row=>row.pre.concat(row.post)),inner);
 for(let j=1;j<t.length;j++){
   const here=t[j],prev=t[j-1],adjacent=prev.post.concat(here.pre);
   here.prev=prev.post.concat(prev.pre).length>0;
   here.zone=adjacent.length?1+Number(adjacent.some(s=>s.flags&4)):0;
   here.cost=sum(adjacent.map(s=>s.sample_ns-s.start_ns));
   ok(here.cost<=here.gap);
 }
 const extra=d.rechecks.map(([k,wait,bad])=>{
   let idx=t.findIndex(r=>r.pre.includes(m[k])||r.post.includes(m[k]));
   return [idx<0?null:idx+1,idx<0?null:t[idx].phase,k,wait,bad];
 });
 return {t,all:readings(inner),pre:readings(t.flatMap(x=>x.pre)),post:readings(t.flatMap(x=>x.post)),extra};
}
const columns=['wall_ns','event_ns','checked'];
function delta(x,y) {
  ok(Number.isSafeInteger(x)&&Number.isSafeInteger(y)&&y>0);
  return Number(BigInt(x-y)*1000000000n/BigInt(y));
}
function contrast(rows,tag){
 const groups=[rows.filter(x=>x.tag==='q0'),rows.filter(x=>x.tag===tag)];
 const ids=Array.from(new Set(groups.flat().map(x=>x.index))).sort((a,b)=>a-b);
 const parts=ids.map(i=>groups.map(g=>g.filter(x=>x.index===i)));
 const counts=parts.map((g,i)=>[ids[i],...g.map(y=>y.length)]);
 const common=parts.filter(g=>g.every(y=>y.length));
 if(!common.length)return {counts,means:null};
 const gcd=(a,b)=>b===0?a:gcd(b,a%b);
 const lcm=common.flat().reduce((n,g)=>n/gcd(n,g.length)*g.length,1);
 const means=columns.map(k=>{
   const cells=common.map(g=>g.map(y=>sum(y.map(x=>x[k]))*(lcm/y.length)));
   const [a,b]=[0,1].map(i=>sum(cells.map(c=>c[i])));
   return {ppb:delta(a,b),per_input:cells.map(([x,y])=>delta(x,y)),sum_a:a,sum_b:b};
 });
 return {counts,means,divisor:lcm*common.length};
}
function segment(rows,tags){
 ok(rows.every(r=>r.zone>=0&&r.zone<=2&&r.gap>=r.cost));
 return {n:rows.length,gap_ns:quad(rows.map(r=>r.gap)),inside_ns:quad(rows.map(r=>r.cost)),
   rest_ns:quad(rows.map(r=>r.gap-r.cost)),arms:Object.fromEntries(['q0',...tags].map(k=>{
      const batch=rows.filter(r=>r.tag===k);
      return [k,[batch.length,...columns.map(col=>sum(batch.map(r=>r[col])))]];
   })),same:Object.fromEntries(tags.map(tag=>[tag,contrast(rows,tag)]))};
}
function sensitivity(part,tags) {
 const tracked={};
 for(const tag of tags){
   const [without,withpoll]=part.map(r=>r.same[tag]);
   if(!withpoll.means||!without.means)continue;
   const ids=u=>u.counts.filter(x=>x[1]&&x[2]).map(x=>x[0]);
   if(JSON.stringify(ids(withpoll))!==JSON.stringify(ids(without)))continue;
   const dif=withpoll.means[0].per_input.map((n,i)=>n-without.means[0].per_input[i]);
   ok(dif.length<16);
   const samples=[];
   for(let mask=0;mask<2**dif.length;mask++)samples.push(sum(dif.map((v,i)=>(mask>>i)&1?v:-v)));
   const observed=sum(dif);
   tracked[tag]={ids:ids(withpoll),difference_ppb:dif,positive:dif.filter(x=>x>0).length,
    signed_sum:observed,two_sided_count:samples.filter(x=>Math.abs(x)>=Math.abs(observed)).length,
    assignments:samples.length};
 }
 return tracked;
}
function inspect(d,item){
 const [id,,phase,tags,hash]=item;
 const {t,...power}=align(d);
 const rows=t.filter(r=>r.phase===phase);
 ok.equal(new Set(rows.map(x=>x.words)).size,1);
 ok.deepEqual(new Set(rows.map(r=>r.tag)),new Set([...tags,'q0']));
 const any=segment(rows,tags);
 const previous=[false,true].map(flag=>segment(rows.filter(x=>x.prev===flag),tags));
 const adjacent=[0,1,2].map(code=>segment(rows.filter(x=>x.zone===code),tags));
 const aligned=t.slice(1).every(x=>x.prev===(x.zone!==0));
 return {id,hash,phase,words_per:rows[0].words,power,any,previous,adjacent,aligned,
         sensitivity:sensitivity(previous,tags)};
}
function run(){
 const trials=sources.map(item=>inspect(source(item),item));
 return {trials,diagnostic:true,causal:false,changes_rank:false,columns};
}
module.exports={inspect,source,sources,align,contrast,run};
if(require.main===module){
 const r=run();
 if(process.argv[2]==='--verify'){
   ok.deepEqual(r,JSON.parse(fs.readFileSync(path.join(__dirname,'exposure68.json'))));
   console.log('R68 replay',r.trials.length,sum(r.trials.map(x=>x.power.all.n)));
 }else console.log(JSON.stringify(r));
}
