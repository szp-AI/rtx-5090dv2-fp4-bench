'use strict';
// Capacity-only check of a balanced c8x64 prefix. Never produces a rate.
const assert=require('node:assert/strict'),fs=require('node:fs'),z=require('node:zlib');
const sha=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const {inspect}=require('./turn_check.cjs');
function layout(){
  const list=[0,14,29,29,14,0].map((k,j)=>[j<3?'layout':'warm',Number(j>=3),0,-1,-1,-1,k]);
  for(let group=0;group<64;group++){
    const index=3+(group>>5),turn=(group>>2)%8,side=(group>>1)&1;
    const reverse=side^(index&1),pair=(index+turn+side+group)%2;
    for(let j=0;j<20;j++){
      const bit=reverse?3-j%4:j%4;
      const mask=[6,5,3,7][bit]&turn;
      const high=Number([1,2,4,7].includes(mask))^Number(j>=8&&j<16);
      list.push([j<4?'prime':'score',index,reverse,pair,turn,j<4?j-4:(j-4)%8,high?(pair?0:29):14]);
    }
  }
  inspect(list);
  return list;
}
function capacity(d){
  assert(d.complete===false && d.simulation===false && d.qualification===false);
  assert(d.profile==='paired-four-v1' && d.seen===true && typeof d.exception_type==='string');
  assert(!('assessment' in d));
  assert.equal(d.image,'2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2');
  assert.equal(d.code,'90739eff8ec55fe8bb2ee8350700e745a078eba8333d8f0bc7b6d099f930639c');
  assert.equal(d.input_contract,'acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96');
  assert.deepEqual(d.capacity_blocks,[6,6,3]);
  assert.deepEqual(d.device_capacity,{c8x64:6});
  const seq=layout();
  assert.equal(sha(JSON.stringify(seq)),d.schedule_sha256);
  assert(d.rows.length>=6 && d.rows.length<seq.length);
  for(const [i,r] of d.rows.entries()){
    assert.equal(r.tag,'c8x64');
    assert.deepEqual([r.phase,r.index,r.side,r.pair,r.rotation,r.position,r.shared_bytes/1024],seq[i]);
    assert(r.words===4177920 && r.count===1 && r.errors===0 && r.boundaries===true);
  }
  return {status:'INCOMPLETE',rows:d.rows.length,planned:seq.length,
    checked_words:d.rows.length*4177920,kib:[0,14,29],blocks_per_sm:d.capacity_blocks,
    warps_per_sm:d.capacity_blocks.map(x=>x*8),throughput:null,qualification:null};
}
if(require.main===module){
  try{
    const d=JSON.parse(z.gunzipSync(fs.readFileSync(process.argv[2])));
    const result=capacity(d);
    for(const [k,v] of Object.entries({complete:true,simulation:true,assessment:{},rows:d.rows.slice(0,5),
            schedule_sha256:'',capacity_blocks:[6,6,6],image:'',qualification:true})){
      assert.throws(()=>capacity({...d,[k]:v}),assert.AssertionError);
    }
    for(const patch of [{shared_bytes:14336},{errors:1},{boundaries:false},{words:0}]){
      const rows=[{...d.rows[0],...patch},...d.rows.slice(1)];
      assert.throws(()=>capacity({...d,rows}),assert.AssertionError);
    }
    console.log(JSON.stringify(result));
  }catch{
    console.error('No matching incomplete c8x64 prefix with a recorded capacity query.');
    process.exitCode=1;
  }
}
module.exports={capacity};
