'use strict';
// Independent R38/R46 decoder. CPU only. node entry.cjs RELEASE
const {join} = require('node:path');
const {readFileSync} = require('node:fs');
const {gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');
const sum = a => a.reduce((s,x)=>s+x,0);
const hash = x => createHash('sha256').update(x).digest('hex');
const kinds = ['fp4','int8'];
const phases = ['small','forward','reverse','observed'];
const goal = 3352000;

function decode(root) {
  function read(name,digest) {
    const raw=readFileSync(join(root,name));
    assert.equal(hash(raw),digest);
    return name.endsWith('.gz')?JSON.parse(gunzipSync(raw)):raw;
  }
  const run = read('r38/DV2-Frontier/partition01.json.gz','85c5ca446c295c401d6139df69dad55f7d652fbdbf8d9bba4c3e58d4e852c60b');
  assert(run.complete && run.runs.length===64);
  const index=JSON.parse(read('r46/matrices/index.json','40503e9c38ebb253afbb15c17ac5d4706da7cfb99bf89ca50f3073e6d1e73a0b'));
  const sums=read('r46/SHA256SUMS','38691d697fe7d8ebcd67fe51824e3ab3720abe0a65cc205a97fbe4342bd2f6c8');
  const pins=new Map(sums.toString('ascii').trim().split('\n').map(row=>row.split('  ').reverse()));
  const decoded=[];
  assert.equal(index.length,64);
  for (const [i,item] of index.entries()) {
    const r=run.runs[i], all=[];
    assert.equal(i,item.run);
    assert(r.placement.eligible===true && r.placement.moved===0 && r.placement.sms===170);
    assert.equal(r.nt*r.requested,256);
    assert.equal(r.grid,170*r.requested);
    for(const part of item.parts) {
      const filename='matrices/'+part;
      const match=read('r46/'+filename,pins.get(filename)).filter(x=>x.run===i);
      assert.equal(match.length,1);
      assert.equal(match[0].first,all.length);
      for (const group of match[0].data) {
        assert.equal(group.length,8);
        all.push(group.map(row=>{
          assert.equal(row.length,r.phase==='observed'?129:2);
          let t=0;
          return row.map((delta,j)=>{
            assert(Number.isSafeInteger(delta)&&delta>=0&&(!j||delta>0));
            return t+=32*delta;
          });
        }));
      }
    }
    assert.equal(all.length,170);
    assert.equal(hash(JSON.stringify(all)),item.sha256);
    const paths=all.flat();
    assert.equal(Math.min(...paths.map(p=>p[0])),0);
    decoded.push({r,paths});
  }
  return decoded;
}

function observe(paths,kind,ops) {
  const hi=Array(129).fill(0), lo=Array(129).fill(Infinity);
  const longest=Array(128).fill(0), shortest=Array(128).fill(Infinity);
  for(const p of paths) for(let j=0;j<=128;++j) {
    hi[j]=Math.max(hi[j],p[j]);
    lo[j]=Math.min(lo[j],p[j]);
    if(j<128) {
      const dt=p[j+1]-p[j];
      shortest[j]=Math.min(shortest[j],dt);
      longest[j]=Math.max(longest[j],dt);
    }
  }
  let peak=1, best=1, j=0;
  const margin=k=>Math.floor(ops*k/goal)-hi[k];
  const width=i=>lo[i+1]-hi[i];
  const hit=[];
  for(let k=1;k<=128;k++) {
    if(k*hi[peak]>peak*hi[k]) peak=k;
    if(margin(k)>=0) hit.push(k);
    if(margin(k)>margin(best)) best=k;
    if(width(k-1)>width(j)) j=k-1;
  }
  const fp=kind==='fp4';
  return {prefix1_ns:hi[1],peak_w:peak,peak_ns:hi[peak],hit:fp?hit:null,
    slack_w:fp?best:null,slack_ns:fp?margin(best):null,
    crossing:{j,common_ns:width(j),shortest_ns:shortest[j],
              prior_max_ns:j?Math.max(...longest.slice(0,j)):null}};
}

function replay(root) {
  const all=decode(root), rows=[], summary={};
  const gaps=all.slice(1).map(({r},i)=>r.start_ns-all[i].r.start_ns-all[i].r.wall_ns);
  assert(gaps.every(n=>n>0));
  for(const kind of kinds) {
    const fp=kind==='fp4', unit_ops=1360*2048*(fp?32768:8192);
    const cases=[];
    for (const [input,seed] of [748731,297208].entries()) for (const blocks of [1,2,4,8]) {
      const result={kind,input,blocks,unit_ops};
      for(const phase of phases) {
        const pos=all.map(({r},i)=>[r,i]).filter(([r])=>r.kind===kind&&r.seed===seed&&
                  r.phase===phase&&r.requested===blocks);
        assert.equal(pos.length,1);
        const [[r,i]]=pos, paths=all[i].paths;
        assert.equal(r.ops,unit_ops*(phase==='small'?1:128));
        const span_ns=Math.max(...paths.map(p=>p.at(-1)));
        assert(span_ns<=r.wall_ns);
        result[phase]={position:i%4,wall_ns:r.wall_ns,span_ns,prior_gap_ns:gaps[i-1]??null,
                       next_gap_ns:gaps[i]??null};
        if(phase==='observed')Object.assign(result,observe(paths,kind,unit_ops));
      }
      rows.push(result);
      cases.push(result);
    }
    const group=all.filter(({r})=>r.kind===kind);
    const inner=group.slice(1).map(({r},j)=>r.start_ns-group[j].r.start_ns-group[j].r.wall_ns);
    const count=f=>fp?cases.filter(row=>f(row)*goal<=unit_ops).length:null;
    const wall_ns=sum(group.map(({r})=>r.wall_ns)),gaps_ns=sum(inner);
    summary[kind]={launches:group.length,ops:sum(group.map(({r})=>r.ops)),wall_ns,
      span_ns:sum(group.map(({paths})=>Math.max(...paths.map(p=>p.at(-1))))),
      elapsed_ns:wall_ns+gaps_ns,gaps_ns,min_gap_ns:Math.min(...inner),max_gap_ns:Math.max(...inner),
      small_hits:count(x=>x.small.span_ns),prefix1_hits:count(x=>x.prefix1_ns),
      small_wall_hits:count(x=>x.small.wall_ns)};
  }
  return {rows,summary};
}
if(require.main===module) console.log(JSON.stringify(replay(process.argv[2])));
module.exports={replay,decode};
