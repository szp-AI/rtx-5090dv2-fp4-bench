'use strict';
// R70, after original replay. Propagate offsets relative to the previous
// compute stop and next compute start. No inter-segment adjacency.
const fs = require('node:fs'), zlib = require('node:zlib');
const assert = require('node:assert/strict'), crypto = require('node:crypto');
const raw = fs.readFileSync(process.argv[2]);
assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),
  '6fb115218b21f3e0f5455c6b80eae25ada7f19bb3a731967a88694e324a91990');
const q = Number(process.argv[3]);
assert([0,1,5,10].includes(q));
const floor = x => Math.max(0, x*1000-(q ? q*x+2000000 : 0));
const ceil = x => x*1000+(q ? q*x+2000000 : 0);
function check(rows,tag) {
  // Independent reverse placement of each launch at its latest start.
  let up=Infinity, kernel=Infinity, down=Infinity;
  for (let i=47; i>=0; --i) {
    const r=rows[i], [u,p,k,t,w]=r.slice(8);
    down=Math.min(r[5],down)-w;
    kernel=Math.min(kernel,down-t)-k;
    up=Math.min(up,kernel-p)-u;
    assert(up>=r[1]);
    down=up+u+p+k+t;
    kernel=up+u+p;
    if (i<47 && ['late','both'].includes(tag)) assert(down>=rows[i+1][2]);
  }
  assert.equal(rows.length,48);
  let available=rows[47][5]*1000-rows[0][1]*1000;
  let stop=null, minimum=0, active=0;
  for(const [i,row] of rows.entries()) {
    const [u,p,k,t,w]=row.slice(8);
    const earliestStop=[-ceil(k)-ceil(p),0,floor(t)+floor(w)];
    const latestStart=[-floor(u)-floor(p),0,ceil(k)+ceil(t)];
    if(stop!==null) {
      const required=Math.max(...stop.map((v,j)=>v-latestStart[j]));
      active+=Number(required>0);
      minimum+=required;
    } else available+=latestStart[0];
    available-=floor(k);
    stop=earliestStop;
  }
  available-=stop[2];
  assert(Number.isSafeInteger(available) && available>=minimum);
  return [minimum,available,active];
}
const segments=JSON.parse(zlib.gunzipSync(raw)).segments.slice(4);
assert.equal(segments.length,32);
const result=[];
for(let i=0;i<32;i+=4) {
  const block=segments.slice(i,i+4);
  assert(block.every(x=>x.run[0]==='paired' && x.run[4]===block[0].run[4]));
  result.push(Object.fromEntries(block.map(s=>[s.run[3],check(s.rows,s.run[3])])));
}
console.log(JSON.stringify(result));
