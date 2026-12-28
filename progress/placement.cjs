'use strict';
// Rediscover all gaps on the raw R46 grids before looking at the R49 list.
// Count the number of boundaries each warp passed at the gap midpoint.
const {decode} = require('./entry.cjs');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');

function replay(root) {
  const raw=readFileSync(join(root,'r49/gaps.json.gz'));
  assert.equal(createHash('sha256').update(raw).digest('hex'),
               'a33ad22c196ea5ef1ae31fae4186ddcf83477c8c6001c544a9444bc3ec344223');
  const data=JSON.parse(gunzipSync(raw)), rows=[];
  assert.equal(data.records.length,16);
  for (const [run,{r,paths}] of decode(root).entries()) {
    if (r.phase!=='observed') continue;
    const first=Math.max(...paths.map(x=>x[0])), last=Math.min(...paths.map(x=>x.at(-1)));
    const times=[...new Set(paths.flat())].filter(t=>t>=first&&t<=last).sort((a,b)=>a-b);
    const gaps=[];
    for(let i=1;i<times.length;i++) {
      const a=times[i-1],b=times[i];
      if(b-a<150000)continue;
      const hist=Array(128).fill(0);
      for(const x of paths) {
        const j=x.findIndex(t=>2*t>a+b)-1;
        assert(j>=0&&j<128&&x[j]<=a&&b<=x[j+1]);
        hist[j]++;
      }
      const indices=hist.flatMap((n,i)=>n?[i]:[]);
      rows.push({run,kind:r.kind,blocks:r.requested,ordinal:gaps.length,position:run%4,
        distinct:indices.length,first_j:indices[0],last_j:indices.at(-1),
        largest:Math.max(...hist),coherent:indices.length===1});
      gaps.push([a,b]);
    }
    const matches=data.records.filter(x=>x.run===run);
    assert.equal(matches.length,1);
    assert.deepEqual(matches[0].gaps.map(g=>[g.left_ns,g.right_ns]),gaps);
  }
  const mixed=rows.filter(x=>!x.coherent);
  return {rows,summary:{gaps:rows.length,same:rows.length-mixed.length,mixed:mixed.length,
    min_distinct_mixed:Math.min(...mixed.map(x=>x.distinct)),
    max_distinct_mixed:Math.max(...mixed.map(x=>x.distinct)),
    max_bucket_mixed:Math.max(...mixed.map(x=>x.largest))}};
}
if (require.main===module)console.log(JSON.stringify(replay(process.argv[2])));
