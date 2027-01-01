'use strict';
// Second implementation of R124 rotation and receipt checks. No device access.
const fs=require('node:fs'),path=require('node:path'),A=require('node:assert/strict'),z=require('node:zlib');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r107'))?'..':'../release');
const get=x=>fs.readFileSync(x),local=f=>get(path.join(__dirname,f)),raw=b=>JSON.parse(z.gunzipSync(b));
const {sha,enc,same,nat}=require(root+'/r107/stream107.cjs'),hash=x=>sha(enc(x));
const locks={"115":"36324962df60c8fc9571820bc4e73b9a1b818bb8c77fa7c6e34c78634a3b35b1","117":"ae72420fac6bd2a277e9f3b2aa0056f56b76d31978c3e7fc1e51e8897a81ff63","118":"2e7bcedf8515e1a8df5697f40c7c74e2a35520b9047dbbaf2b4e85130838cccc","119":"ca8c99baf151a2ad6cb0ad7204416a170ecfc2ef5fb2a65f0d15cfdb71fdc209","120":"d27e89160471afce6f4d0e3fe8ed93235ee7a12a698a3f7586ec4ef8b5e9a510","122":"752f17403b38315e7a41d8c695c62dbddd373d5d0e844f0299bcc299f812dd64","123":"c060bc390e6eaa0fa9c71204b17cb82dc2e075f202df87b9566bfaeb244deffc"},rotation={"1":[0,25,20,3,28,23,15,10,5,18,13,8],"3":[0,16,3,22,8,27,14,0,19,6,25,12],"6":[0,3,6,9,12,15,13,16,19,22,25,28]};
for(const [k,h] of Object.entries(locks)){
  const base=path.join(root,'r'+k);
  const file=get(path.join(base,'SHA256SUMS'));
  A.equal(sha(file),h);
  for(const line of String(file).trimEnd().split(/\r?\n/)){
    const [expected,name]=line.split('  ');
    A.equal(path.basename(name),name);
    A.equal(sha(get(path.join(base,name))),expected);
  }
}
const parent=require(root+'/r115/check115.cjs');
const q=require(root+'/r107/check107.cjs'),ord=require(root+'/r115/order115.cjs');
const {describe,assess}=parent;
const index1=[0,13,9,18,1,27,6,2,15,24,20,3,29,8,21,17,26,22,5,14,10,23,19,28,11,7,16,12,25,4];
function policy(){
  const v={locks,parent:parent.policy(),index1,rotation,shared_limit:1,marker_period:12,
    direct_compute_stages:[106,113],require_for_these:[105,116],idle_samples:12,
    sources:Object.fromEntries(['parents124.py','queue124.py','audit124.py','run124.py'].map(k=>[k,sha(local(k))]))};
  const b=local('policy124.json');
  A.equal(String(b),enc(v)+'\n');return sha(b);
}
function phase(m,i){
  if(!m)return i%30;
  const k=(rotation[m][i%12]+Math.floor(i/12))%30;
  return m===1?index1[k]:k;
}
function identity(v,doc){
  const observations=v.observations,queries=doc.paired_queries;
  A.equal(observations.length,queries.length);A(queries.length>0);
  let dual=0,min_valid=Infinity,min_shared=Infinity;
  for (const [i,row] of observations.entries()){
    A(Array.isArray(row)&&row.length===6&&row.every(x=>nat(x)&&x<2**31));
    const [a,b,x,y,u,j]=row;
    A(Array.isArray(queries[i])&&queries[i].length===10&&queries[i].every(nat));
    const [_,mask,,,,,w,z,n,bad]=queries[i];
    A.equal(mask,+(w>0)+2*(z>0));A([1,2,3].includes(mask));
    A.equal(mask,+(x>0)+2*(y>0));A.equal(mask===3,j>0);
    A(x<=a&&a<=w&&y<=b&&b<=z&&j<=x&&j<=y&&j<=u&&u<=a&&u<=b);
    A(u-j<=a+b-x-y&&bad>=a-x+b-y-Math.min(a-x,b-y,u-j)&&bad<=n);
    A(u-j<=bad&&bad<=n-Math.max(j,x+y-u));
    A(BigInt(u)<=BigInt(w)+BigInt(z)-BigInt(n)&&a+b-u<=n&&a-u<=n-z&&b-u<=n-w);
    min_valid=Math.min(min_valid,x+y-j);
    if(j){dual++;min_shared=Math.min(min_shared,j)}
  }
  const summary={polls:queries.length,dual,min_valid,min_shared:dual?min_shared:0};
  A.deepEqual(v,{observations,management:doc.samples.length+5,context:2,summary});
  return summary;
}
function receipt(proof,expected,rows){
  if(expected===null){A.equal(proof,null);return null}
  const {description,marks,...rest}=proof;
  A.deepEqual(rest,{});A.deepEqual(description,expected);A.deepEqual(description,describe(expected.label));
  const n=rows.length;A.equal(marks.length,n);
  let total=0;
  for(const [i,row] of rows.entries()){
    const mark=marks[i];
    A.equal(mark.length,7);A(mark.every(nat));
    A.deepEqual(mark.slice(0,5),[i,phase(expected.fold,i),Math.floor(i/6)%2?0x69:0x96,expected.copies,expected.bytes]);
    const a=mark[5],b=mark[6];
    A(row[6]<=a&&a<b&&b<=row[7]&&(!i||rows[i-1][7]<=a));
    total+=b-a;
  }
  return {label:expected.label,copies:n*expected.copies,checked_bytes:n*expected.bytes,check_ns:total,
     marks:hash(marks),records:n,rotation_count:new Set(marks.map(w=>w[1])).size,phase_pairs:new Set(marks.map(w=>30*(w[0]%12)+w[1])).size};
}
function verify(blob,decks,decision,key,prior,fixture=false){
  const {prefix,identity:ids,screen_records:screens,...data}=raw(blob),host=data.mode==='rehearsal';
  if(host){A.deepEqual(screens,{});A.equal(ids,null)}
  else {
    if(prior)A.deepEqual(prior.screens,screens);
    for(const k of [106,113])if(k in decision.sources){
      A.equal(screens[k][0],decision.sources[k]);
      for(const index of [k,105,116]){
        A(Array.isArray(screens[index])&&screens[index].length===2);
        A(screens[index].every(s=>/^[0-9a-f]{64}$/.test(s)));
      }
    }
  }
  if(!host){
    A(decision.selected);A.deepEqual(decision.selected,decision.ranked[0]);
    if(decision.selected.prefix){
      A.deepEqual(decision.selected.executable,q.identity(106,'c31'));
      A.deepEqual(decision.selected.rank.slice(3),[113,decision.selected.prefix.label]);
    }
  }
  const rows=data.segment.rows,expected=host?describe(prefix.description.label):decision.selected.prefix;
  const v=q.verify(z.gzipSync(JSON.stringify(data),{level:1}),decks,decision,key,prior,fixture);
  return {...v,screens,identity:host?null:identity(ids,data),source:sha(blob),prefix:receipt(prefix,expected,rows),joint:host?null:ord.witness(rows,data.segment.decisions.at(-1))};
}
function main(args){
  const kind=args.shift(),key=policy();
  if(kind==='--policy'){
    A.equal(args.length,0);console.log('R124 policy',key);return;
  }
  const answer=JSON.parse(get(0));
  if(kind==='--pipe')return require('./test124.cjs').trial(answer,key);
  A.equal(kind,'--audit');A(args.length>=3);
  const decks=args.splice(0,2).map(get),sample=get(args.shift()),pilot=answer.prior?get(args.shift()):null;
  const files={};
  while(args.length){
    const n=args.shift();A(['93','96','97','101','106','113'].includes(n)&&!Object.hasOwn(files,n));
    files[n]=n==='93'?Array.from({length:3},()=>get(args.shift())):get(args.shift());
  }
  const decision=Object.keys(files).length?assess(files,answer.checks):null;
  if(decision===null)A.equal(answer.checks,null);
  const first=pilot?verify(pilot,decks,decision,key,null):null;
  same(first,answer.prior);
  const out=verify(sample,decks,decision,key,first);
  same(out,answer.report);console.log('R124',out.mode,out.shots,out.prefix?.checked_bytes??0,out.joint?.feasible??null,out.duration_pass,out.all_1800s);
}
module.exports={policy,describe,assess,receipt,verify,identity};
if(require.main===module)main(process.argv.slice(2));
