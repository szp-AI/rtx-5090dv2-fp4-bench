'use strict';
// Reconstruct conditions from the physical sequence only. No rotation code is shared.
const assert=require('node:assert/strict'),fs=require('node:fs');
function audit(records,mode){
  const serial=mode==='int8', size=serial?3:8, groups=serial?8:4, length=serial?602:922;
  assert.equal(records.length,groups*length);
  const cells=new Map(),trials=[0,0],sums=[0,0],lags=Array.from({length:20},()=>[0,0]);
  for(let g=0;g<groups;g++){
    const seq=records.slice(g*length,(g+1)*length), bits=seq.map(q=>q[4]).join('');
    const positions=Array.from({length:size},()=>[]);
    for(let i=0;i<seq.length;i++){
      const [side,input,half,pos,bit,j,history]=seq[i];
      assert.equal(j,g*length+i);
      assert([0,1].includes(bit)&&[0,1].includes(side));
      assert.equal(half,Number(2*g>=groups));
      if(pos<0)continue;
      assert(i>=20&&pos<size);
      assert.equal(history,bits.slice(i-5,i));
      positions[pos].push(i);
      const key=[side,input,pos,history,...seq.slice(i-5,i).map(a=>a[1])].join('/');
      if(!cells.has(key))cells.set(key,[[],[]]);
      cells.get(key)[bit].push([half,j]);
      trials[bit]++;
      // Equal nominal work. Confound it by both history and position.
      sums[bit]+=100000000+parseInt(history,2)*91137+input*892+side*114+pos*117+Number(bits[i-3])*4000000;
      for(let s=1;s<=20;s++)lags[s-1][bit]+=Number(bits[i-s]);
    }
    for(let p of positions){
      assert.equal(p.length,64);
      assert.equal(new Set(p.map(i=>bits.slice(i-5,i+1))).size,64);
      for(let s=1;s<=20;s++){
        let bins=[0,0,0,0];
        for(let i of p)bins[Number(bits[i-s])*2+Number(bits[i])]++;
        assert.deepEqual(bins,[16,16,16,16]);
      }
    }
  }
  assert.equal(cells.size,serial?384:512);
  for(const [a,b] of cells.values()){
    for(const v of [a,b])assert.deepEqual(v.map(z=>z[0]),[0,1]);
    assert.equal(a[0][1]+a[1][1],b[0][1]+b[1][1]);
  }
  assert.equal(sums[0],sums[1]);assert.equal(trials[0],trials[1]);
  assert(lags.every(v=>v[0]===v[1]));
  return {mode,matched_cells:cells.size,scored_batches:trials,lag3_hits:lags[2],synthetic_gain_pct:0};
}
if(require.main===module){
  const bundle=JSON.parse(fs.readFileSync(0));
  for(const mode of ['int8','fp4']){
    const a=bundle[mode];
    console.log(audit(a,mode));
    for(const i of [19,23,34,73,a.length-1]){
      a[i][4]^=1;
      assert.throws(()=>audit(a,mode));
      a[i][4]^=1;
    }
  }
}
module.exports={audit};
