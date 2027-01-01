'use strict';
// Second implementation of R115 routing and receipt checks. No device access.
const fs=require('node:fs'),path=require('node:path'),A=require('node:assert/strict'),z=require('node:zlib');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r107'))?'..':'../release');
const get=x=>fs.readFileSync(x),local=f=>get(path.join(__dirname,f)),raw=b=>JSON.parse(z.gunzipSync(b));
const {sha,enc,same,nat}=require(root+'/r107/stream107.cjs'),hash=x=>sha(enc(x));
const locks={r74:'9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2',
  r107:'8b903a79e63ae64c95d1849681aa1c07bb023568d6088b9d3a936022c3b3ee55',
  r113:'9e03c4baf2e0bbf501d1b747ba3abe1b1ffa247523b1028bdc424659a63d225a',
  r114:'13f9cefd7e71b4c51c81faa479d92ce2f7dd01aa6014eeccabaccd7edeea93e5'};
for(const [folder,digest] of Object.entries(locks)){
  const base=path.join(root,folder),sums=get(path.join(base,'SHA256SUMS'));
  A.equal(sha(sums),digest);
  for(const line of String(sums).trim().split(/\r?\n/)){
    const [h,name]=line.split('  ');
    A(/^[a-zA-Z0-9._-]+$/.test(name));A.equal(sha(get(path.join(base,name))),h);
  }
}
const q=require(root+'/r107/check107.cjs'),p=require(root+'/r113/check113.cjs');
const t=require(root+'/r112/check112.cjs'),ord=require('./order115.cjs'),spec=p.plan();
const F=['tap0','tap1','tap3','tap6'];
function bounds(){
  const trials=144,threshold=95,reserved=120;
  let c=1n,tail=0n;
  for(let i=0;i<=trials;i++){
    if(i>=threshold)tail+=c;
    c=c*BigInt(trials-i)/BigInt(i+1);
  }
  const included=q.bounds().contrasts+spec.rule.contrasts,union=tail*BigInt(reserved);
  A.equal(included,114);A(union*100n<(1n<<144n));
  return {included,trials,threshold,reserved,union_numerator:String(union),denominator:String(1n<<144n),
          requires_fair_independent_assignment:true};
}
function describe(label){
  A(F.includes(label));
  const fold=Number(label.at(-1)),programs=Array.from({length:30},(_,i)=>t.schedule(i,fold));
  const core=q.identity(106,'c31');
  A.equal(core.module,spec.keys[label]);A.deepEqual(core.args,spec.args[label]);
  A.equal(core.image,spec.arms[core.module].image);
  return {label,fold,bytes:t.sizes(fold),copies:programs[0].length,layout:hash(programs),plan:hash(spec),fill:17,
    consumer:'e7588ada689c0153e5a6f6eb77fccb8f89c17f8757cca18fa674d4e77c42629a'};
}
function policy(){
  const keys=['route115.py','order115.py','bridge115.py','audit115.py','run115.py'];
  const regression=sha(local('order115.json'));
  A.equal(regression,'f7a8771a835bf539a4a60711003d7638f7dedcfde5ca83b0e047bfcf0bd734b9');
  const v={prior:q.policy(),locks,sources:Object.fromEntries(keys.map(x=>[x,sha(local(x))])),
    joint:{permille:1,pad_ps:2000000,regression},family:bounds(),returns:F.map(describe),
    domain:sha(get(root+'/r114/domain114.json')),ring:6,rotation:30,required:true,
    rank:'worst total, wall, launches, study, label',shared_pilot_limit:1};
  const file=local('policy115.json');A.deepEqual(JSON.parse(file),v);
  A.equal(String(file),enc(v)+'\n');return sha(file);
}
function assess(files,reviews,fixture=false){
  A(Object.keys(files).length>0);
  const {113:b,...old}=files,{113:entry,...others}=reviews;
  A.deepEqual(Object.keys(files).sort(),Object.keys(reviews).sort());
  const first=Object.keys(old).length?q.assess(old,others,fixture):{ranked:[],sources:{}};
  const sources={...first.sources},ranked=first.ranked.map(x=>({...x,prefix:null}));
  if(b){
    p.assess(b,entry,fixture);sources['113']=sha(b);
    if(files[106]){
      A.equal(raw(b).validation,raw(files[106]).validation);
      A.deepEqual(entry.capacity_blocks,reviews[106].capacity_blocks);
    }
    const u=entry.results,label=u.selected;
    A.deepEqual(u.candidates,u.advance?[label]:[]);
    if(u.advance){
      A(entry.timing_usable&&entry.event_excess===0&&u.primary.pass_gate===true);
      const core=q.identity(106,'c31'),blocks=entry.capacity_blocks[core.module];
      A(nat(blocks)&&blocks>0&&blocks*core.threads<=1536&&blocks*core.threads*core.reg<=65536);
      const totals=['wall_ns','inside_ns','event_ns'].map(x=>{
        const row=u.plain[x][label];A(row.n===48&&nat(row.ns)&&row.ns>0);return row.ns;
      });
      ranked.push({blocks,executable:core,fixed_48_ns:totals,screen:sources['113'],
          prefix:describe(label),rank:[Math.max(...totals),totals[0],31,113,label]});
    }
  }
  ranked.sort((x,y)=>{
    for(const k of [0,1,2,3,4])if(x.rank[k]!==y.rank[k])return x.rank[k]<y.rank[k]?-1:1;
    return 0;
  });
  return {sources,ranked,selected:ranked[0]??null,bounds:bounds()};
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
    A.deepEqual(mark.slice(0,5),[i,i%30,Math.floor(i/6)%2?0x69:0x96,expected.copies,expected.bytes]);
    const a=mark[5],b=mark[6];
    A(row[6]<=a&&a<b&&b<=row[7]&&(!i||rows[i-1][7]<=a));
    total+=b-a;
  }
  return {label:expected.label,copies:n*expected.copies,checked_bytes:n*expected.bytes,check_ns:total,
     marks:hash(marks),records:n,rotation_count:Math.min(n,30)};
}
function verify(blob,decks,decision,key,prior,fixture=false){
  const {prefix,...data}=raw(blob),host=data.mode==='rehearsal';
  if(!host){
    A(decision.selected);A.deepEqual(decision.selected,decision.ranked[0]);
    if(decision.selected.prefix){
      A.deepEqual(decision.selected.executable,q.identity(106,'c31'));
      A.deepEqual(decision.selected.rank.slice(3),[113,decision.selected.prefix.label]);
    }
  }
  const rows=data.segment.rows,expected=host?describe(prefix.description.label):decision.selected.prefix;
  const v=q.verify(z.gzipSync(JSON.stringify(data),{level:1}),decks,decision,key,prior,fixture);
  return {...v,source:sha(blob),prefix:receipt(prefix,expected,rows),joint:host?null:ord.witness(rows,data.segment.decisions.at(-1))};
}
function main(args){
  const kind=args.shift(),key=policy();
  if(kind==='--policy'){
    A.equal(args.length,0);console.log('R115 policy',key);return;
  }
  const answer=JSON.parse(get(0));
  if(kind==='--pipe')return require('./test115.cjs').trial(answer,key);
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
  same(out,answer.report);console.log('R115',out.mode,out.shots,out.prefix?.checked_bytes??0,out.joint?.feasible??null,out.duration_pass,out.all_1800s);
}
module.exports={policy,describe,assess,receipt,verify};
if(require.main===module)main(process.argv.slice(2));
