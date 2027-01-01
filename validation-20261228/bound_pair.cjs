'use strict';
// Replay the anonymous set evidence. The private machine seal is checked only in the local Python replay.
const path=require('node:path'),a=require('node:assert/strict'),fs=require('node:fs');
const crypto=require('node:crypto'),z=require('node:zlib');
const root=fs.existsSync(path.join(__dirname,'six_dual.cjs'))?__dirname:path.join(__dirname,'..','public');
const hash=raw=>crypto.createHash('sha256').update(raw).digest('hex');
const local=name=>fs.readFileSync(path.join(__dirname,name));
function files(){
 const result={};
 for(const name of ['bound_pair.py','bound_screen.py','card_scope.py','engine_scope.py','adapter_match.py'])
    result[name]=hash(name.startsWith('bound_')?local(name):fs.readFileSync(path.join(root,name)));
 return result
}
function guards(points,checks){
 let last=new Set(),prior=null,surviving=[true,true],initial=null,
     only=0,minActive=Infinity,minLink=Infinity,age=0,prev=[true,true];
 a(Array.isArray(points)&&points.length===checks.length&&points.length);
 for(let t=0;t<points.length;t++){
   const pair=points[t],len=checks[t].slice(1,3),sum=checks[t][3];
   a(Array.isArray(pair)&&pair.length===2);
   const enabled=len.map(n=>n>0);
   a(enabled.some((ok,j)=>ok&&prev[j]));
   prev=enabled;
   const codes=new Map();
   pair.forEach((list,j)=>{
     a(Array.isArray(list)&&!!list.length===enabled[j]&&list.length<=len[j]);
     surviving[j]&&=enabled[j];
     let old=-1;
     for(const code of list){
       a(Number.isSafeInteger(code)&&code>old);
       old=code;codes.set(code,(codes.get(code)||0)+1)
     }
   })
   const current=new Set(codes.keys()),count=enabled[0]+enabled[1];
   if(count===1)only++;
   const both=[...current].filter(k=>codes.get(k)===2);
   a(current.size<=sum&&both.length<=len[0]+len[1]-sum&&sum>=Math.max(...len));
   const active=count===1?[...current]:both;
   a(active.length);
   if(prior!==null){
      const links=active.filter(k=>prior.has(k));
      a(links.length);minLink=Math.min(minLink,links.length)
   }
   minActive=Math.min(minActive,active.length);
   initial=initial===null?new Set(active):new Set(active.filter(k=>initial.has(k)));
   for(const k of [...current].sort((u,v)=>u-v)){
      if(!last.has(k))a.equal(k,age++);
   }
   prior=new Set(active);last=current
 }
 return {reads:points.length,paired:points.length-only,single:only,min_target:minActive,min_continuing:Number.isFinite(minLink)?minLink:null,
    transitions:points.length-1,full_rows:initial.size,full_readers:surviving.filter(Boolean).length}
}
function verify(mode,raw,info,evidence,sim=false){
 a(['six','mosaic'].includes(mode));
 const plan=JSON.parse(local('bound_plan.json'));
 a.equal(plan.schema,'target-witness-1');a.deepEqual(plan.runner,files());
 const impl=require(path.join(root,mode+'_dual.cjs'));
 a.deepEqual(impl.audit(raw,sim),info);
 a.equal(info.gap_ok,true);
 return supplementary(mode,raw,info,evidence,sim,plan)
}
function supplementary(mode,raw,info,evidence,sim,plan){
 let d=JSON.parse(z.gunzipSync(raw));
 a.equal(d.kind,sim?'simulation':'observation');
 a.equal(d.fixture,sim?true:undefined);a.equal(d.complete,true);
 a.equal(d.plan,plan.plans[mode]);a.equal(info.capture,hash(raw));
 let reads=d.pdh_pair.reads;
 const index=['locked','idle','active','before_release','released'].map((label,i)=>{
    let cp=[0,12,13,d.checkpoints.length-1,d.checkpoints.length][i];
    let stop=cp?d.checkpoints[cp-1][1]:-1;
    if(cp)a(stop>=0);
    let j=reads.findIndex(x=>x[0]>stop);
    return [label,cp,j===-1?reads.length:j]
 });
 const expected={schema:plan.schema,plan:d.plan,runner:plan.runner,capture:hash(raw),checkpoints:index,mode,kind:d.kind,target:evidence.target};
 a.deepEqual(evidence,expected);
 return guards(evidence.target,reads)
}
function graph(){
 const r={available:0,both_gap:0,linked:0,reader_gap:0,sequences:0,target_gap:0,whole:0};
 const has=(v,j)=>!!(v&(1<<j));
 const all=[];
 for(let code=0;code<64;code++){
   const readers=[code%8,code>>3],live=[0,1].filter(j=>readers[j]);
   const names=[0,1,2].filter(k=>live.length&&live.every(j=>has(readers[j],k)));
   all.push({live,names})
 }
 const any=(x,y)=>x.some(n=>y.includes(n));
 const every=(x,y,z)=>x.some(n=>y.includes(n)&&z.includes(n));
 for(const u of all)for(const v of all)for(const w of all){
    r.sequences++;
    if(!u.names.length||!v.names.length||!w.names.length)continue;
    r.available++;
    const overlap=k=>any(u[k],v[k])&&any(v[k],w[k]);
    const same=overlap('names'),live=overlap('live');
    if(same&&live){
       r.linked++;
       if(['names','live'].every(k=>every(u[k],v[k],w[k])))r.whole++;
    }else if(same)r.reader_gap++;
    else if(live)r.target_gap++;
    else r.both_gap++;
 }
 return r
}
function synthetic(input){
 a.deepEqual(input.summary.graph,graph());
 a.equal(input.cases.length,2);
 let negative=0;
 for(const [i,row]of input.cases.entries()){
   a.equal(row.simulated,true);
   const mode=['six','mosaic'][i],raw=Buffer.from(row.data,'base64'),p=row.proof,plan=JSON.parse(local('bound_plan.json'));
   const result=verify(mode,raw,row.report,p,true);
   const expected=input.summary[mode];
   a.deepEqual(result,expected.pairs);
   a.equal(JSON.parse(z.gunzipSync(raw)).rows.length,expected.rows);
   a.equal(row.report.observed_words,expected.words);
   const reject=proof=>{a.throws(()=>supplementary(mode,raw,row.report,proof,true,plan));negative++};
   a.throws(()=>verify(mode,raw,row.report,p,false));negative++;
   for(const name of Object.keys(p)){
      let m=structuredClone(p);delete m[name];reject(m)
   }
   for(let j=0;j<5;j++)for(let k=0;k<3;k++){
     let m=structuredClone(p);m.checkpoints[j][k]='bad';reject(m)
   }
   for(const x of [[],[[1],[0]],[[0],[0,0]],[[false],[0]],[[0,1,2],[0]],[[1],[1]],[[1.5],[0]],[[],[1]]]){
     let m=structuredClone(p);m.target[0]=x;reject(m)
   }
   for(const extra of [{target:p.target.slice(1)},{newKey:1},{capture:'x'},{plan:'x'},{runner:{}},{kind:'observation'},{mode:'other'}])reject({...p,...extra});
 }
 for(const [hist,reads]of [
   [[[[0],[0]]],[[0,1,1,2,0]]],
   [[[[0],[0]],[[1],[1]]],[[0,1,1,1,0],[1,1,1,1,0]]],
   [[[[0],[]],[[],[0]]],[[0,1,0,1,0],[1,0,1,1,0]]],
   [[[[0,1],[0,1]],[[0],[0]],[[0,1],[0,1]]],[[0,2,2,2,0],[1,1,1,1,0],[2,2,2,2,0]]]
 ]){
   a.throws(()=>guards(hist,reads));negative++
 }
 console.log('CPU identity rehearsal only',input.summary.graph.linked,input.summary.graph.whole,'negative tests',negative)
}
if(require.main===module){
 if(process.argv.length===3&&process.argv[2]==='--pipe')synthetic(JSON.parse(fs.readFileSync(0,'utf8')));
 else{
    a.equal(process.argv.length,4);
    const file=name=>fs.readFileSync(path.join(process.argv[3],name));
    const observed=verify(process.argv[2],file('observed.json.gz'),JSON.parse(file('summary.json')),JSON.parse(z.gunzipSync(file('scope.json.gz'))));
    console.log('Replayed numeric record. Machine seal needs separate local check.',observed);
 }
}
module.exports={guards,graph,verify};
