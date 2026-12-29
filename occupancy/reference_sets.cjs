'use strict';
// Independent range check by scanning every page in both source books.
// Run the original verifiers separately for timing and receipt reconstruction.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const [root,out]=process.argv.slice(2);
function read(folder,f,pin){
  const b=fs.readFileSync(path.join(folder,f));
  assert.equal(sha(b),pin);
  return f.endsWith('.json')?JSON.parse(b):b;
}
const short=read(root,'r70/fixtures70.json','54de3ad02d948972b5385f2003881ca1483426d488ad8ad04ec1a7dca256c24a');
const paired=read(root,'r73/fixed73.json','cbaeef4aa65fc40c2d344ed1e8136cfa0bf7dee0f49c53e3c699b1f030010527');
const summary=read(root,'r66/summary.json','750bc234f0e33f624338a7721a486715a17d57b122f985aa400b264e53e9a514');
const recorded=read(root,'r74/analysis74.json','df737a7221464b9f1a76423a87efb350a12db511fa0154dda13c1ec27541c499');
const expected=[summary.receipts.matched_batches,short.pages.length,
                paired.pages.reduce((n,b)=>n+b.length/2176,0),recorded.pilot.groups,recorded.duration.groups];
const counts=expected.map(()=>0),items=[];
const pins=['0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39',
            'f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344'];
for(const [side,pin] of pins.entries()){
  const buf=read(out,'ref'+side+'.bin',pin);
  for(let p=0;p<5380;++p){
    const page=buf.subarray(1088*p,1088*(p+1));
    const matches=[side===1 && p<3598,side===0 && p<25,p>=5120 && p<5153,
                   side===0?p>=128 && p<192:p>=3625 && p<3689,
                   side===0 && p>=256 && p<3940];
    if(matches[1]){
      assert.equal(page.toString('hex'),short.rows[p]);
      assert.equal(sha(page),short.pages[p]);
    }
    if(matches[2]){
      const at=(p-5120)*2176;
      assert.equal(page.toString('hex'),paired.pages[side].slice(at,at+2176));
    }
    const index=matches.indexOf(true);
    if(index===-1)continue;
    assert.equal(index,matches.lastIndexOf(true));
    counts[index]++;
    for(let j=0;j<16;j++)items.push(page.subarray(64*j,64*(j+1)));
  }
}
assert.deepEqual(counts,expected);
for(const start of [0,32]){
  const sorted=items.map(b=>b.subarray(start,start+32)).sort(Buffer.compare);
  for(let i=1;i<sorted.length;++i)assert(Buffer.compare(sorted[i-1],sorted[i])<0);
}
console.log(JSON.stringify({pages:counts,distinct_each:items.length,device_pass:null}));
