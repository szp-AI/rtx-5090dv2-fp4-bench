'use strict';
// Independent backward FIFO and event-span check, integer picoseconds.
const fs = require('node:fs'), path = require('node:path'), zlib = require('node:zlib');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const read = name => fs.readFileSync(path.join(process.argv[2],name));
const unzip = b => JSON.parse(zlib.gunzipSync(b));
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const min = (...xs) => xs.reduce((x,y)=>x<y?x:y);
const pos = x => x>0n?x:0n;

function bounds(rows, error) {
  const L = n => pos((1000n-error)*BigInt(n)-2000000n);
  const H = n => (1000n+error)*BigInt(n)+2000000n;
  const a=rows[0], b=rows.at(-1);
  let available=1000n*BigInt(b[5]-a[1])-L(a[8])-L(a[9])-L(b[11])-L(b[12]);
  const grid=[32n,16n,8n,4n,2n,1n,0n], credit=grid.map(()=>0n);
  let denominator=0n, earlier=0n;
  for(let i=rows.length-1;i>=0;--i){
    available-=L(rows[i][10]);
    if(i<2) continue;
    const [u,p]=rows[i].slice(8), k=rows[i-1][10], v=rows[i-2][10];
    denominator+=H(u);
    // Guaranteed intersection at lag 1 is at least
    // min(m, lambda * (P + m)) - lambda * gap.
    const m=min(L(u),pos(L(k)-H(p)));
    grid.forEach((q,j)=>{credit[j]+=min(32n*m,q*(L(p)+m));});
    // Project start of the upload relative to the boundary between kernels.
    // Check both extremes. Moving farther from either endpoint can only help.
    const overlap = x => pos(min(x+L(u),L(v))-pos(x));
    earlier+=min(overlap(L(p)-H(k)),overlap(H(p)-L(k)));
  }
  assert(available>=0n);
  const one=grid.map((q,j)=>pos(credit[j]-q*available)/32n).reduce((a,b)=>a>b?a:b);
  const v=[denominator,one,pos(earlier-2n*available),available].map(Number);
  assert(v.every(Number.isSafeInteger));
  return v;
}

function fifo(rows, relaxed){
  const low=t=>relaxed?Math.max(0,99*t-1e8):100*t;
  let x=Infinity,z=Infinity,u=Infinity;
  for(let i=rows.length-1;i>=0;--i){
    const r=rows[i], span=r[11]+r[12];
    x=Math.min(x,101*r[5]+1e8);
    z=Math.min(z,x-low(span));
    x=Math.min(x,z+(relaxed?101*span+1e8:100*span));
    z-=low(r[10]);
    u=Math.min(u,z)-low(r[8]);
    if(u<101*r[1])return false;
  }
  return true;
}

function triples(rows){
  const lo=t=>Math.max(0,99*t-1e8);
  let bad=0;
  for(let i=2;i<rows.length;++i){
    let limit=101*rows[i][5]+1e8-lo(rows[i][11]+rows[i][12]);
    for(let j=i;j>i-2;--j){
      const p=rows[j-1], q=rows[j];
      limit=Math.min(limit-lo(q[10]),limit+101*(q[11]+q[12])+1e8-lo(p[11]+p[12]));
    }
    if(limit-lo(rows[i-2][10])<101*rows[i-2][1])++bad;
  }
  return bad;
}

const result={};
function add(key,seg,continuous=false){
  const r=seg.rows;
  assert.equal(r.length,seg.units);
  const v={n:seg.units,wall:seg.end_ns-seg.start_ns,event:r.reduce((a,b)=>a+b[10],0),
           bounds:[0n,1n,5n,10n].map(t=>bounds(r,t))};
  if(continuous)v.fifo=[fifo(r,false),fifo(r,true),triples(r)];
  (result[key]??=[]).push(v);
}
for(const f of ['r70/capture70','r73/first73','r73/second73']){
  for(const s of unzip(read(f+'.json.gz')).segments){
    if(s.run[0]==='paired') add(f.slice(0,4)+s.run[3],s);
  }
}
const idx=read('r74/catalog74.json');
assert.equal(sha(idx),'0bcd6e4c17a0ed5d344ccb013fa7eb390f82c5304d7eafdd3cd4b9a47ba89b31');
for(const [tag,d] of Object.entries(JSON.parse(idx))){
  const buf=Buffer.concat(d.parts.map((v,i)=>{
    const q=unzip(read('r74/'+v.name));
    assert.equal(q.sequence,i);
    assert.equal(q.mode,tag);
    return Buffer.from(q.bytes,'base64');
  }));
  assert.equal(sha(buf),d.capture);
  add('r74/'+tag,unzip(buf).segment,true);
}
console.log(JSON.stringify(result));
