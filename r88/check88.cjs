'use strict';
const A=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const root=fs.existsSync(path.resolve(__dirname,'../r74'))?'../':'../release/';
const read=f=>fs.readFileSync(path.resolve(__dirname,f));
const archive='9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2';
const src='dc976d13db1e333ba7ba6e00bd2673f94f360c93a80032ce00aca626dcc1207c';
const pinned=(f,h)=>{const x=read(f);A.equal(hash(x),h);return x};
for(const line of pinned(root+'r74/SHA256SUMS',archive).toString('ascii').trimEnd().split('\n')){
  const [h,file]=line.split('  ');A.equal(file,path.basename(file));pinned(root+'r74/'+file,h);
}
const {readRun}=require(root+'r74/check74.cjs');
const {plan,rebuild}=require(root+'r74/independent74.cjs');
const json=f=>JSON.parse(read(f));
const seeds=['r40/plan.json','r66/plan0.json'].map(f=>json(root+f));
const U=1n<<26n,S=Array.from({length:64},(_,i)=>i),fields=S.filter(x=>![0,1,2,3,4,5,8,16,32].includes(x));
const samples=[[0,2048],[0,3071],[1,58000],[1,59023],[0,4096],[0,63039]];
const MASKS=[4,8,12,9,13,14];
function canonical(d){
  if(Array.isArray(d))return d.map(canonical);
  if(d!==null&&typeof d==='object')return Object.fromEntries(Object.keys(d).sort().map(k=>[k,canonical(d[k])]));
  return d;
}
function enc(x){return JSON.stringify(canonical(x))}
// Recreate the two finite synthetic weight tables using their public integer
// seeds. Each uniform choice among four values takes the two leading bits
// of the first MT word in one 53-bit sample.
function weights(seed){
  A(Number.isSafeInteger(seed)&&seed>=0&&seed<2**32);
  const x=new Uint32Array(624),scramble=(a,m)=>Math.imul(a^(a>>>30),m);
  x[0]=19650218;
  for(let j=1;j<624;j++)x[j]=scramble(x[j-1],1812433253)+j;
  let i=1;
  for(let round=0;round<2;round++){
    for(let k=0;k<(round?623:624);k++){
      const a=scramble(x[i-1],round?1566083941:1664525);
      x[i]=(x[i]^a)+(round?-i:seed);
      i++;
      if(i===624){x[0]=x[623];i=1}
    }
  }
  x[0]=0x80000000;
  const w=[];
  for(let j=0;j<256;j++){
    const y=(x[j]&0x80000000)|(x[j+1]&0x7fffffff);
    x[j]=x[(j+397)%624]^(y>>>1)^((y&1)?0x9908b0df:0);
    if(j%2)continue;
    let t=x[j];
    t^=t>>>11;t^=(t<<7)&0x9d2c5680;t^=(t<<15)&0xefc60000;t^=t>>>18;
    w.push([-2,-1,1,2][t>>>30]);
  }
  return [w.slice(0,64),w.slice(64)].map(row=>{
    if(row.filter(x=>Math.abs(x)===2).length%2===0)row[63]=Math.abs(row[63])===2?1:-2;
    return row;
  });
}
function walsh(row){
  const a=[...row];
  for(let offset=1;offset<64;offset*=2){
    for(let x=0;x<64;x++)if((x&offset)===0){
      const b=a[x],c=a[x+offset];
      a[x]=b+c;a[x+offset]=b-c;
    }
  }
  return a;
}
function parity(k){
  let s=0;
  for(let i=0;i<6;i++)s^=(k>>i)&1;
  return s;
}
function tags(z,d){
  d=BigInt(d);
  const x=((2n*d+3n)*z+d*153973n)%U,y=((x^0x2345678n)*0x183def1n+d)%U;
  const arr=S.map(j=>Number(j===5));
  for(const [i,f] of fields.entries()){
    if(i<52)arr[f]=Number(((i<26?x:y)>>BigInt(i%26))&1n);
    else arr[f]=parity(Number(x>>BigInt(6*(i-52))));
  }
  return arr;
}
function study(){
  pinned(root+'r40/host.c',src);
  const groups=[],sigs=new Set(),mag=new Set();
  A.equal(fields.length,55);A.equal(0x15739b1%2,1);
  A(BigInt(86080*510)<U);
  for(const [deck,p] of seeds.entries()){
    A.equal(p.native_source,src);A.equal(p.shots,86080);
    for(const [half,row] of weights(p.seed).entries()){
      const s=walsh(row);A(s.every(x=>Math.abs(x)%2===1));
      A.deepEqual(walsh(s),row.map(x=>x*64));
      groups.push({deck,half,spectrum:s,weights:row});
      mag.add(enc(row.map(Math.abs)));
      for(const k of S)sigs.add(enc(S.map(i=>Math.abs(s[i^k]))));
    }
  }
  A.equal(mag.size,4);A.equal(sigs.size,256);
  const info={groups,shifts:sigs.size,fields:fields.slice(0,26),source:src,
    panels:(58944+2048)*510,upper:86080*510,tag_domain:Number(U),
    distinct_inputs:true,distinct_outputs:true,independent_random_draws:false};
  let examples=[];
  for(const [d,i] of samples)for(const m of [0,1,2,3,4,5,504,505,506,507,508,509]){
    const z=(BigInt(510*i+m)*0x15739b1n+BigInt(seeds[d].nonce))%U;
    const q=(m+i)%6,mask=[MASKS[q],MASKS[5-q]],stored_signs=[],absolute_B=[],first_column=[];
    for(let h=0;h<2;h++){
      const g=groups[2*d+h];
      stored_signs.push(...tags(z,1+h));absolute_B.push(...g.weights.map(Math.abs));
      const s=tags(z,h+4),off=Number((z>>BigInt(6*h))&63n);
      for(const u of S)first_column.push((1-s[u]*2)*g.spectrum[u^off]);
    }
    examples.push(hash(enc({mask,stored_signs,absolute_B,first_column})));
  }
  A.equal(new Set(examples).size,72);
  return {info,examples,device:false};
}
function external(){
  const d=JSON.parse(pinned('external88.json','d0a5944d3f49bd4ff972a6aa0502225baa3b9a0fdb8e931ebb342cc24f0e8130'));
  A.equal(d.scalar_and_vector,true);A.equal(d.tests,6);A.equal(d.cases.length,6);
  A.equal(d.words,294912);
  for(const [i,x] of d.cases.entries()){
    A.equal(i,x.case);A.equal(x.words,49152);
    A(x.low>=-(2**21)&&x.high<=2**21&&x.low<=x.high);
    A(Number.isInteger(x.low/16384)&&Number.isInteger(x.high/16384));
    if(i<=2){
      const v=[2**21,-(2**21),0][i];
      A.equal(x.low,v);A.equal(x.high,v);A.equal(x.zeros,v?0:x.words);
      const b=Buffer.alloc(4*x.words);
      for(let j=0;j<x.words;j++)b.writeFloatLE(v,4*j);
      A.equal(x.ref,hash(b));
    }else A(x.zeros>0&&x.zeros<x.words);
  }
}
function expected(mode,books=null){
  const refs=json(root+'r74/analysis74.json')[mode],catalog=json(root+'r74/catalog74.json')[mode];
  const x=readRun(catalog,mode),d=JSON.parse(require('node:zlib').gunzipSync(x,{maxOutputLength:80*1024*1024})),v=d.segment;
  const n=mode==='pilot'?2048:58944,decks=[0,0],seen=new Set();
  let left=n;
  for(const [deck,lo,last] of plan.periods[mode]){
    const count=Math.min(left,last-lo);
    left-=count;decks[deck]+=count;
    for(let i=lo;i<lo+count;i++){
      const key=deck*86080+i;
      A(i>=0&&i<86080);seen.add(key);
      if(mode==='pilot')A(deck===0?i>=2048&&i<3072:i>=58000&&i<59024);
      else A(deck===0&&i>=4096&&i<63040);
    }
  }
  A.equal(left,0);A.equal(seen.size,n);A.equal(hash(x),refs.source);
  A.equal(hash(enc(plan)),d.series);
  A.equal(v.rows.length,n);A.equal(n,v.units);A.equal(v.errors,0);A.equal(v.guards,true);
  A.equal(v.end_ns-v.start_ns,refs.ns);
  A.equal(v.words,n*4177920);A.equal(v.record_hash,refs.record);
  A.equal(v.page_hashes.length,n/16);
  A.equal(new Set(v.page_hashes).size,n/16);
  const pages_digest=hash(Buffer.concat(v.page_hashes.map(h=>Buffer.from(h,'hex'))));
  if(books){
    const receipts=rebuild(books,mode).slice(0,n/16);
    A.deepEqual(receipts.map(hash),v.page_hashes);
    A.equal(hash(Buffer.concat(receipts)),refs.record);
  }
  const tiles=n*510,words=tiles*128*64,pair=tiles*128*16,physical=[0,0,0,0,0];
  // Count support in the contiguous physical quartets before any K permutation.
  for(const mask of MASKS){
    const lo=mask&3,hi=mask>>2;
    A(lo<hi);
    for(const side of [0,1]){
      const live=2*Number((lo>>1)===side)+2*Number((hi>>1)===side);
      physical[live]+=pair/6;
    }
  }
  A.equal(physical.reduce((x,v,i)=>x+i*v,0),words);
  const summary={shots:n,tiles,paired_groups:pair,each_mask:pair/6,permuted_groups:2*pair,physical_quartets:physical,
    inputs:12552120*n,results:words,exact_dot_terms:128*words,output_bytes:4*words,retained_terms:words*64,
    max_abs_quarter_prefix:64*2*65536,conventional_ops:String(BigInt(words)*128n*65536n*2n),
    groups:n/16,decks,pages_digest,record:refs.record,capture:refs.source,mode};
  const source=Object.fromEntries(['bind88.py','replay88.py','lane88.c'].map(k=>[k,hash(read(k))]));
  return {scope:'cpu_replay',archive,source,checks:{negative:499,full_groups:6,scalar_words:401080320},summary,device:false};
}
function main(args){
  A([0,2].includes(args.length));
  const books=args.length?args.map(x=>fs.readFileSync(x)):null;
  A.deepEqual(study(),JSON.parse(pinned('support88.json','d36c9f4b2714ab17d1305f5dd323b51a3ae0491da2192bdfafca51c2ebb3e403')));
  external();
  let panels=0;
  for(const k of ['pilot','duration']){
    const d=expected(k,books);
    A.equal(read(k+'88.json').toString(),enc(d)+'\n');
    console.log(k,d.summary.groups,'groups',d.summary.results,'words',d.summary.record);
    panels+=d.summary.tiles;
  }
  A.equal(panels,31105920);
  console.log('Public evidence and synthetic panels agree. No new device timing.');
}
module.exports={study,expected,enc,external,weights,walsh};
if(require.main===module)main(process.argv.slice(2));
