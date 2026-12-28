'use strict';
// Independent replay with integer range updates instead of a binary search for each day.
// Input is the locally filtered, validated numeric transcript. No network or device API.
const fs = require('node:fs');
const z = require('node:zlib');
const assert = require('node:assert/strict');
const [source, file] = process.argv.slice(2);
const bin = fs.readFileSync(source);
const input = JSON.parse(bin[0]===31 ? z.gunzipSync(bin) : bin);
const expected = JSON.parse(fs.readFileSync(file));
assert.equal(input.schema,'peakminer-numeric-1');
assert.equal(input.unit,2**53);
const day=86400;
const first=input.parts[0].reports[0][0]+day;
const end=input.parts.at(-1).reports.at(-1)[0];
const length=end-first+1;
assert(Number.isSafeInteger(length) && length>0);
assert(expected.schema==='prl-tail-distribution-1' && expected.unit===input.unit &&
       expected.seconds===day && expected.target===3837, 'histogram contract');
assert(length===expected.histogram.reduce((s,v)=>s+v[2],0),'snapshot coverage mismatch');
const known=new Int32Array(length+1), raw=new Int32Array(length+1);
let prev=0;
for (const p of input.parts) {
    assert(p.first>=prev && p.last>=p.first);
    prev=p.last;
    const receipts=p.outcomes.filter(r=>r[1]==='ok').map(r=>r[0]);
    const invalid=p.outcomes.filter(r=>r[1]==='invalid').map(r=>r[0]);
    if (p.outcomes.length) assert(p.reports.length);
    let prior=-1;
    const pool = p.outcomes.filter(e=>e[1]==='ok'||e[1]==='invalid');
    let position=0, ok=0;
    const counts=[0,0];
    for(const r of p.reports){
        assert(Number.isSafeInteger(r[0]) && r[0]>prior && (prior<0 || r[0]-prior<=70));
        prior=r[0];
        for(const [j,hits] of [receipts,invalid].entries()){
            const n=r[j+2];
            assert(Number.isSafeInteger(n) && counts[j]<=n && n<=hits.length);
            assert((n===0 || hits[n-1]<=r[0]) && (n===hits.length || hits[n]>=r[0]));
            counts[j]=n;
        }
        // A single cursor must be consistent with both counters.
        while(position < counts[0]+counts[1]) ok+=Number(pool[position++][1]==='ok');
        assert(ok===counts[0], 'ambiguous joint counter prefix');
    }
    for(const [i,t] of receipts.entries()){
        assert(Number.isSafeInteger(t) && t>=p.first && t<=p.last && (!i || t>=receipts[i-1]));
        const a=Math.max(0,t-first), b=Math.min(length,t-first+day);
        if(a>=b) continue;
        raw[a]++; raw[b]--;
        if (i<counts[0]){known[a]++;known[b]--;}
    }
}
const by=new Map();
let x=0,y=0;
for(let k=0;k<length;k++){
    x+=raw[k];y+=known[k];
    const tag=x+','+(x-y);
    by.set(tag, (by.get(tag)||0)+1);
}
const hist=[...by].map(([key,n])=>[...key.split(',').map(Number),n])
    .sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
assert(require('node:util').isDeepStrictEqual(hist,expected.histogram),'histogram mismatch');
assert.equal(x+raw[length],0);
assert.equal(y+known[length],0);
console.log('Confirmed',length,'windows and',hist.length,'bins.');
