'use strict';
// Independent R82 audit. Decode every instruction and infer its dependence
// on the three binary factors directly from all eight byte values.
const fs=require('node:fs'),P=require('node:path'),H=require('node:crypto'),Z=require('node:zlib'),a=require('node:assert/strict');
const {inspect,profile}=require('./image_scope.cjs');
const digest=b=>H.createHash('sha256').update(b).digest('hex');
const catalog='842ecc2ead1ad127c375099d817ce2134f92fe4a18e047e80df4890dbc0c1f3a';
const extra='5989e372274d88b9d137d12b7af0183d8aae85c0c8c9ce804a81e8c0c1762cbe';
const orig=[0,2,21,23,150];
const range=n=>Array.from({length:n},(_,i)=>i);
function canonical(){
  let items=[];
  function dfs(prefix,seen,maxRow,maxCol){
    if(prefix.length===8){items.push(prefix);return}
    for(let x=0;x<8;x++){
      const r=x>>2,c=x&3;
      if((seen>>x)&1||r>maxRow+1||c>maxCol+1)continue;
      dfs(prefix.concat(x),seen|(1<<x),Math.max(r,maxRow),Math.max(c,maxCol));
    }
  }
  dfs([],0,-1,-1);a.equal(items.length,840);return items;
}
function baseOrder(raw,items,trace){
  const perms=[];
  for(const i of range(4))for(const j of range(4))for(const k of range(4))if(i!==j&&j!==k&&k!==i)perms.push([i,j,k,6-i-j-k]);
  for(let rank=0;rank<840;rank++){
    const v=raw[rank][1].filter(r=>r.length===7);
    if(!v.every((r,k)=>[0,1,3,4,5,6].every(h=>r[h]===trace[k][h])))continue;
    for(const op of perms){
      if(v.every((r,k)=>12+4*op[(r[2]-12)/4]===trace[k][2])){
        return [rank,items[rank].map(x=>(x&4)+op[x&3])];
      }
    }
  }
  a.fail('no route');
}
function stats(diff){
  const d=new Map();
  for(const [pos,v,w] of diff){
    const key=[pos%16,v,w].join(',');
    d.set(key,1+(d.get(key)||0));
  }
  const kinds=[...d.entries()].map(([k,n])=>k.split(',').map(Number).concat(n));
  kinds.sort((x,y)=>x[0]-y[0]||x[1]-y[1]||x[2]-y[2]);
  return {bytes:diff.length,slots:new Set(diff.map(t=>t[0]>>4)).size,kinds,change_digest:digest(JSON.stringify(diff))};
}
function differences(images){
  const body=images.map(x=>x.text.subarray(x.bounds[2],x.bounds[3]));
  const outer=images.map(x=>Buffer.concat([x.text.subarray(0,x.bounds[0]),x.text.subarray(x.bounds[1],x.bounds[2]),x.text.subarray(x.bounds[3])]));
  const exterior_labels=outer.map(u=>outer.findIndex(t=>u.equals(t)));
  a.deepEqual(exterior_labels,[0,1,2,3,2,3,0,1]);
  const changes=[[],[],[]],union=new Set(),spans=[new Set(),new Set(),new Set()];
  let union_bytes=0;
  for(let k=0;k<body[0].length;k++){
    const vals=body.map(t=>t[k]);
    if(vals.every(v=>v===vals[0]))continue;
    const axis=[0,1,2].filter(t=>vals.every((v,i)=>v===vals[i&(1<<t)]));
    a.equal(axis.length,1);
    const j=axis[0];
    a(images.every(t=>t.ops[(t.bounds[2]+k)>>4].startsWith('OMMA.')));
    changes[j].push([k,vals[0],vals[1<<j]]);
    if(k%16!==15)spans[j].add(k>>4);
    union.add(k>>4);union_bytes++;
  }
  a.deepEqual(spans[1],spans[2]);a([...spans[0]].every(s=>!spans[1].has(s)));
  a.deepEqual(changes.map(x=>x.length),[64,126,128]);
  const dist=(p,q)=>{a.equal(p.length,q.length);let count=0;for(let k=0;k<p.length;k++)count+=+(p[k]!==q[k]);return count};
  const axes=['U','H','D'].map((name,j)=>{
    const edges=range(8).filter(t=>!(t&(1<<j))).map(t=>[t,t|(1<<j)]);
    return {name,edges,loop:stats(changes[j]),exterior_bytes:edges.map(([i,k])=>dist(outer[i],outer[k])),
             file_bytes:edges.map(([i,k])=>dist(images[i].data,images[k].data))};
  });
  const matched=[];
  for(let i=0;i<8;i++)for(let j=i+1;j<8;j++)if(outer[i].equals(outer[j])){
    let n=0;
    for(let s=0;s<body[i].length;s+=16)if(!body[i].subarray(s,s+16).equals(body[j].subarray(s,s+16)))n++;
    matched.push([i,j,dist(body[i],body[j]),n]);
  }
  a(matched.length===4&&matched.every(([u,v,m,n])=>(u^v)===6&&m===254&&n===95));
  return {axes,exterior_labels,matched,union_bytes,union_slots:union.size};
}
function compute(source,file){
  const input=fs.readFileSync(source),refs=fs.readFileSync(P.join(__dirname,'cube82_refs.json'));
  a.equal(digest(input),catalog);a.equal(digest(refs),extra);
  const raw=JSON.parse(Z.gunzipSync(input)),extraFiles=JSON.parse(refs),items=canonical();
  const cache=JSON.parse(Z.gunzipSync(fs.readFileSync(file)));a.equal(cache.length,8);
  const images=[],rows=[],signatures=new Set();
  for(let i=0;i<8;i++){
    const q=i<5?raw[orig[i]][0]:{...raw[orig[i&3]][0],...extraFiles[i-5]};
    const pair=cache[i].map(x=>Buffer.from(x,'base64'));
    a.equal(pair.length,2);
    const x=inspect(...pair,q);
    if(i)a.deepEqual(x.bounds,images[0].bounds);
    const z=profile(x,q);
    signatures.add(z.key);
    a.equal(z.adj,(i&2)?62:0);a.equal(z.h,z.adj);
    for(const [slot,values] of z.parts){
      const parent=raw[orig[i&3]][1][slot],donor=raw[(i&4)?150:0][1][slot];
      a.deepEqual(values,parent.map((v,j)=>j===0||j===3?donor[j]:v));
    }
    for(let j=x.bounds[2]/16;j<x.bounds[3]/16;j++){
      if(i&&!x.ops[j].startsWith('OMMA.'))a.equal(x.ops[j],images[0].ops[j]);
    }
    const [rank,route]=i<5?[orig[i],items[orig[i]]]:baseOrder(raw,items,z.parts.map(t=>t[1]));
    rows.push([i,rank,route.join(''),z.adj,z.h,q.unit_sha256,digest(pair[0]),...x.keys.slice(1,4)]);
    images.push(x);
  }
  a.equal(signatures.size,1);
  const [height,registers,loop_slots,renames,adjacent_A,...extras]=JSON.parse([...signatures][0]);
  const hist=arr=>[...new Set(arr)].map(u=>[u,arr.filter(v=>v===u).length]);
  const common={rows:height,registers,loop_slots,renames,adjacent_A,other_hints:extras.slice(0,4),
      matrix_gap_counts:hist(extras[4]),instruction_gap_counts:hist(extras[5])};
  const columns=['cell','base_rank','source_order','adjacent_B','B_reuse','unit','file','loop','long','exterior'];
  return {schema:'r82-cube-1',catalog,extra,columns,rows,common,contrasts:differences(images),device_run:null,throughput:null};
}
if(require.main===module){
  a.equal(process.argv.length,4);
  const actual=compute(process.argv[2],process.argv[3]);
  a.deepEqual(actual,JSON.parse(fs.readFileSync(P.join(__dirname,'cube82.json'))));
  console.log('OK Node: 8 images. Distinct loop bytes and instruction sites',actual.contrasts.union_bytes,actual.contrasts.union_slots);
}
module.exports={compute,differences,canonical};
