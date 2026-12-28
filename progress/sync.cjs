// Node 24, offline. Usage: node sync.cjs RELEASE
// Equal completed segments per path. Local success is not whole-device throughput.
'use strict';
const assert = require('node:assert/strict');
const {readFileSync, lstatSync} = require('node:fs');
const {join} = require('node:path');
const {gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');
const sha = b => createHash('sha256').update(b).digest('hex');
const work = 170 * 16384 * 32768;
const budget = w => Number(BigInt(w) * BigInt(work) / 3352000n);

function locked(root, file, pin) {
  const p = join(root,file);
  assert(lstatSync(p).isFile());
  const raw = readFileSync(p);
  assert.equal(sha(raw),pin);
  return raw;
}

function path(deltas) {
  assert.equal(deltas.length,129);
  let t = 0;
  return deltas.map((d,j) => {
    assert(Number.isSafeInteger(d) && d >= 0 && d < 2**24 && (!j || d > 0));
    return t += 32*d;
  });
}

function* traces(root) {
  const gz = (name,pin) => JSON.parse(gunzipSync(locked(root,name,pin)).toString('utf8'));
  locked(root,'r58/windows.py','bf5cabb7b083a06c4b83f793348e2e116a3a6849e130aaba20b9cb447c88921d');
  const block = gz('r57/fp4.json.gz','9c57a22cc2833e4156e29742d161eef3ee35165e86dcb235013fcb53ff3dda2b');
  for (const key of ['count','eligible','issue','pipe']) {
    assert.equal(block[key].length,key === 'count' ? 3 : 2);
    for (const [n,[,grid]] of block[key].entries()) {
      assert.equal(grid.length,170);
      yield [['block',key,n],grid.map(path)];
    }
  }
  locked(root,'r46/markers.py','a77722b639ca4bcbcf3b5fb58ba436973a3f89659f3fa9e71549450d889e4b7d');
  locked(root,'r38/DV2-Frontier/locality.cu','57672b139c90a024580b6214d34e41446db792615a29c131212bf3ab8cf91f02');
  locked(root,'r42/offsets.json.gz','370b242bb5e3ace2a88ce2360f33d8c4839dfba460da5261ae150df2b1a1e7a7');
  const doc = gz('r38/DV2-Frontier/partition01.json.gz','85c5ca446c295c401d6139df69dad55f7d652fbdbf8d9bba4c3e58d4e852c60b');
  const ix = JSON.parse(locked(root,'r46/matrices/index.json','40503e9c38ebb253afbb15c17ac5d4706da7cfb99bf89ca50f3073e6d1e73a0b'));
  const hashes = locked(root,'r46/SHA256SUMS','38691d697fe7d8ebcd67fe51824e3ab3720abe0a65cc205a97fbe4342bd2f6c8');
  const pins = new Map(hashes.toString('ascii').trim().split('\n').map(x => x.split('  ').reverse()));
  assert(doc.complete === true && doc.runs.length === 64 && ix.length === 64);
  const seen = new Set();
  for (const [i,row] of doc.runs.entries()) {
    if (row.phase !== 'observed' || row.kind !== 'fp4') continue;
    assert([1,2,4,8].includes(row.requested) && [748731,297208].includes(row.seed));
    assert.equal(row.ops,128*work);
    assert.equal(row.grid,170*row.requested);
    assert.equal(row.nt*row.requested,256);
    seen.add([row.seed,row.requested].join('/'));
    const item = ix[i], groups = [];
    assert.equal(item.run,i);
    for (const [j,file] of item.parts.entries()) {
      assert.equal(file,'observed-'+i+'-'+j+'.json.gz');
      const name = 'matrices/'+file;
      const parts = gz('r46/'+name,pins.get(name));
      assert.equal(parts.length,1);
      const [part] = parts;
      assert(part.run === i && part.first === groups.length && part.data.length > 0);
      for (const group of part.data) {
        assert.equal(group.length,8);
        const g = group.map(path);
        assert(Math.max(...g.map(v=>v[0])) < Math.min(...g.map(v=>v[128])));
        groups.push(g);
      }
    }
    assert.equal(groups.length,170);
    assert.equal(sha(JSON.stringify(groups)),item.sha256);
    yield [['warp',i,row.requested],groups.flat()];
  }
  assert.equal(seen.size,8);
}

// Closed intervals in real time. The only feasible starts for a path are
// the union of [t[j+w]-B,t[j]]. Strictly increasing markers sort both ends.
// Store each union as a flat list of disjoint pairs. Keep single-point ties.
function append(a,lo,hi) {
  if (a.length && lo <= a[a.length-1]) a[a.length-1] = Math.max(hi,a[a.length-1]);
  else a.push(lo,hi);
}
function intersection(a,b) {
  const out = [];
  for (let i=0,j=0;i<a.length && j<b.length;) {
    const lo = Math.max(a[i],b[j]), hi = Math.min(a[i+1],b[j+1]);
    if (lo <= hi) append(out,lo,hi);
    if (a[i+1] === hi) i+=2;
    if (b[j+1] === hi) j+=2;
  }
  return out;
}

function measure(id,rows,first=0) {
  // Restrict candidate start indices only. Do not subtract each path's
  // marker at 64, since those offsets enter both synchronization tests.
  assert(first === 0 || first === 64);
  const starts = Array(129).fill(Infinity), ends = Array(129).fill(-Infinity);
  let minimax52_ns = Infinity;
  for (const t of rows) {
    for (let j=0;j<=128;j++) {
      starts[j] = Math.min(starts[j],t[j]);
      ends[j] = Math.max(ends[j],t[j]);
    }
    for (let j=0;first===0 && j<=76;j++) {
      let longest = 0;
      for (let k=j;k<j+52;k++) longest = Math.max(longest,t[k+1]-t[k]);
      minimax52_ns = Math.min(minimax52_ns,longest);
    }
  }
  assert.equal(starts[0],0);
  let maxLocal=0, maxSame=0, maxCommon=0;
  let local51=0, start51=0, zeroTime51=0, localGE52=0;
  let slack51_ns, deficitGE52_ns=Infinity, countGE52=0;
  let followCount=0, followMin_ns=Infinity;
  let bestW=0, bestNS=0;
  for (let w=1;w<=128-first;w++) {
    const B = budget(w);
    let common = null, minimum = Infinity;
    for (let j=first;j<=128-w;j++) {
      if (ends[j+w]-starts[j] <= B) maxSame=w;
    }
    for (const t of rows) {
      const union = [];
      for (let j=first;j<=128-w;j++) {
        const ns = t[j+w]-t[j];
        if (ns < minimum) minimum = ns;
        if (ns > B) {
          if (w >= 52) deficitGE52_ns = Math.min(deficitGE52_ns,ns-B);
          continue;
        }
        append(union,t[j+w]-B,t[j]);
        if (w === 51) {
          local51++;
          if (j === 0) start51++;
          if (t[j] === 0) zeroTime51++;
          if (j+w < 128) {
            followCount++;
            followMin_ns = Math.min(followMin_ns,t[j+w+1]-t[j+w]);
          }
        }
        if (w >= 52) localGE52++;
      }
      common = common === null ? union : intersection(common,union);
    }
    if (minimum <= B) maxLocal=w;
    if (common.length) maxCommon=w;
    if (w === 51) slack51_ns = B-minimum;
    if (w >= 52) countGE52 += (129-first-w)*rows.length;
    assert((maxSame !== w || maxCommon === w) && (maxCommon !== w || maxLocal === w));
    // Exact ns per segment comparison. Every possible product is below 2^53:
    // 128 segments * (2^24-1) ticks * 32 ns * 128.
    if (w >= 52 && (!bestW || minimum*bestW < bestNS*w)) {
      bestW=w;
      bestNS=minimum;
    }
  }
  if (first === 64) return {maxLocal,maxSame,maxCommon};
  assert.equal(countGE52,rows.length*77*78/2);
  const secondHalf = measure(id,rows,64);
  assert(secondHalf.maxLocal <= maxLocal && secondHalf.maxSame <= maxSame &&
         secondHalf.maxCommon <= maxCommon);
  return {case:id,paths:rows.length,maxLocal,maxSame,maxCommon,local51,start51,
          zeroTime51,localGE52,bestGE52:{w:bestW,ns:bestNS},minimax52_ns,secondHalf,
          slack51_ns,deficitGE52_ns:Number.isFinite(deficitGE52_ns)?deficitGE52_ns:null,
          followCount,followMin_ns:followCount?followMin_ns:null,countGE52};
}

function main(root) {
  assert.deepEqual(intersection([0,3,5,8],[3,5]),[3,3,5,5]);
  assert.deepEqual(intersection([1,2,8,12],[3,7,9,11]),[9,11]);
  // The actual captures happen to give maxSame == maxCommon. Exercise a
  // shifted local segment for which only different indices can agree.
  function single(start,idx) {
    const t = [start];
    for (let j=0;j<128;j++) t.push(t[j]+(j===idx ? 1000 : 65536));
    return t;
  }
  for (const offset of [0,1]) {
    const shifted = measure([], [single(0,1), single(65536+budget(1)-1000+offset,0)]);
    assert.deepEqual([shifted.maxLocal,shifted.maxSame,shifted.maxCommon],[1,0,1-offset]);
  }
  const late = measure([], [single(0,64),single(100000,64)]);
  assert.deepEqual(late.secondHalf,{maxLocal:1,maxSame:0,maxCommon:0});
  const burst = pos => Array.from({length:129},(_,j) => {
    const fast = Math.max(0,Math.min(51,j-pos));
    return (j-fast)*200000 + Math.floor(fast*budget(51)/51);
  });
  const edge = measure([], [burst(0),burst(77)]);
  assert.deepEqual([edge.local51,edge.followCount,edge.followMin_ns,edge.slack51_ns,
                    edge.deficitGE52_ns,edge.countGE52],
                   [2,1,200000,0,budget(51)+200000-budget(52),6006]);
  const rows = [];
  for (const [id,t] of traces(root)) rows.push(measure(id,t));
  assert.equal(rows.length,17);
  const sum = k => rows.reduce((n,r) => n+r[k],0);
  return {B51_ns:budget(51),B52_ns:budget(52),rows,
          totals:{paths:sum('paths'),local51:sum('local51'),start51:sum('start51'),
                  zeroTime51:sum('zeroTime51'),localGE52:sum('localGE52'),
                  followCount:sum('followCount'),countGE52:sum('countGE52')}};
}
module.exports = {traces};
if (require.main === module) {
  try {
    assert.equal(process.argv.length,3);
    console.log(JSON.stringify(main(process.argv[2])));
  } catch {
    console.error('Offline marker verification failed. Supply the pinned public RELEASE tree.');
    process.exitCode=1;
  }
}
