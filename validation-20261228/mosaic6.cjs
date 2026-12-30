'use strict';
// Logical output-to-warp inverse, shape bounds, and optional local disassembly review.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const read=s=>fs.readFileSync(path.join(__dirname,s));
const q=JSON.parse(read('mosaic6.json')),m=q.math;
const array=(n,f)=>Array.from({length:n},(_,i)=>f(i));
const W=510*128*64;
function inverse(p,r,c){
  if(c<6)return [8*p+2*(r>>1)+Math.floor(c/3),3*(r&1)+c%3];
  if(r<6)return [4080+2*p+Math.floor(r/3),2*(r%3)+c-6];
  const group=Math.floor(p/3),side=p%3;
  if(side===2)return [5100+2*group+r-6,c-2];
  return [5100+2*group+side,2*(r-6)+c-6];
}
function stats(warps){
  const totals=[0,0,0,0,0],worst=totals.slice();
  for(const w of warps){
    assert.equal(w.length,6);
    const rows=new Set(),cols=new Set(),panels=new Set();
    for(const [p,r,c] of w){rows.add(p*8+r);cols.add(p*8+c);panels.add(p);}
    const v=rows.size+cols.size,desc=rows.size+panels.size;
    [v,v*4+desc,v*128+desc,desc,v*16+desc].forEach((t,i)=>{
      totals[i]+=t;worst[i]=Math.max(worst[i],t);
    });
  }
  return {total:totals,worst,cells:sha(JSON.stringify(warps))};
}
function shapeBounds(){
  // Build one whole warp by extending an ordered list of occupied rectangles.
  const bounds=Array.from({length:3},()=>[Infinity,Infinity,Infinity]);
  const counts=[0,0,0];
  function put(left,min,boxes,rr,cc){
    if(left===0){
      const i=boxes>1?2:rr===2&&cc===3?0:1;
      counts[i]++;
      const v=rr+cc;
      [v,4*v+rr+boxes,128*v+rr+boxes].forEach((t,j)=>bounds[i][j]=Math.min(t,bounds[i][j]));return;
    }
    for(let a=1;a<=left;a++)for(let b=1;b<=left;b++)
      for(let n=Math.max(min,a,b);n<=Math.min(left,a*b);n++)put(left-n,n,boxes+1,rr+a,cc+b);
  }
  put(6,1,0,0,0);
  const minima=[Infinity,Infinity,Infinity];
  for(let h=0;h<=3*8;h++)for(let mixed=2;mixed<=32-h;mixed++)
    for(let j=0;j<3;j++)minima[j]=Math.min(minima[j],h*bounds[0][j]+(32-h-mixed)*bounds[1][j]+mixed*bounds[2][j]);
  assert.deepEqual(m.bound,{minimum:bounds,bound:minima,relaxed_counts:counts});
}
function geometry(){
  assert.equal(m.device,false);assert.equal(m.words,W);assert.equal(m.ops,W*65536*256);
  assert.equal(m.warps,5440);assert.equal(m.distinct_union,6171);assert.deepEqual(m.classes,[24,6,2]);
  const slots=array(5440,()=>[]),warp=array(32,()=>[]),prior=array(32,()=>[]);
  for(let p=0;p<510;p++)for(let c=0;c<8;c++)for(let r=0;r<8;r++){
    let [g,h]=inverse(p,r,c);assert.ok(h>=0&&h<6&&g>=0&&g<5440);
    assert.equal(slots[g][h],undefined);
    slots[g][h]=[p,r,c];
    if(p<3){
      const z=g<4080?g:g<5100?g-4080+24:g-5100+30;
      warp[z][h]=[p,r,c];
      const a=p===2?r*4+(c>>1):p*16+4*(r>>1)+(c>>1);
      prior[a][p===2?4+(c&1):2*(r&1)+(c&1)]=[p,r,c];
    }
  }
  assert.deepEqual(m.plans[0],stats(warp));
  assert.deepEqual(m.plans[1],stats(array(32,k=>warp[4*(k&7)+(k>>3)])));
  assert.deepEqual(m.prior,stats(prior));
  assert.deepEqual(m.bound.bound,m.plans[0].total.slice(0,3));
  const all=stats(slots);
  assert.deepEqual(all.total,m.plans[0].total.map(x=>x*170));
  for(let j=0;j<4;j++){
    let width=2<<j,groups=[0,0,0],blocks=[0,0,0],folded=0;
    for(let b=0;b<5440;b+=width){
      const group=b+width>5100?2:b+width>4080?1:0;
      blocks[group]++;groups[group]+=width;
      for(let w=b;w<b+width;w++){
        if(group===2&&w<5100)folded++;
        if(group===0)assert.equal(slots[w][0][2]+2,slots[w][2][2]);
        if(group===1)assert.equal(slots[w][0][1]+2,slots[w][4][1]);
        if(group===2&&w<5100)assert.deepEqual(slots[w][4],[slots[w][0][0],slots[w][0][1]+2,6]);
        if(group===2&&w>=5100)assert.notEqual(slots[w][0][0],slots[w][4][0]);
      }
    }
    assert.deepEqual(q.plan[j],{threads:width*32,groups,blocks,folded,cells:all.cells});
  }
}
function cpuRows(){
  const ans=[];
  for(let sample=0;sample<2;sample++)for(const n of [1,32768]){
    for(let tag=0;tag<8;tag++)for(let fault=0;fault<=(n===1?0:2);fault++){
      for(const nt of [64,128,256,512]){
        const rejected=tag<4?17000:17000-2*({64:0,128:0,256:4,512:12})[nt];
        const diff=[0,rejected*128,W*sample][fault];
        ans.push([tag,nt,n,fault,diff,diff].join(' '));
      }
    }
  }
  assert.equal(q.cpu.tests,ans.length);assert.equal(q.cpu.total_words,ans.length*W);
  assert.equal(q.cpu.correct_words,128*W);assert.equal(q.cpu.blind_control,32);
  assert.equal(q.cpu.changed,ans.reduce((n,row)=>n+Number(row.split(' ').at(-1)),0));
  return ans.concat('HOST ONLY PASS');
}
function compileCheck(key,pair){
  const [record,sass]=pair,v=q.rows[key];
  for(const name of ['reg','image','text','source'])assert.equal(record[name],v[name]);
  for(const name of ['stack','spillin','spillout'])assert.equal(record[name],0);
  const inst=[];
  for(const x of sass.split('\n')){
    const match=x.match(/^\s*\/\*([0-9a-f]+)\*\/\s+([^;]+);/);
    if(!match)continue;
    assert.equal(parseInt(match[1],16),inst.length*16);
    inst.push(match[2].trim());
  }
  assert.equal(inst.length,v.program_length);
  const branches=[];
  for(let i=0;i<inst.length;i++){
    const hit=inst[i].match(/\bBRA(?:\.U)?\b.+0x([0-9a-f]+)$/);
    if(!hit)continue;
    const to=parseInt(hit[1],16)/16;
    if(to<i&&inst.slice(to,i+1).some(op=>op.includes('OMMA.')))branches.push([to,i]);
  }
  assert.equal(branches.length,v.paths.length);
  assert.equal(inst.filter(z=>z.includes('STG.')).length,v.paths.length*24);
  let previous=0;
  branches.forEach(([lo,hi],i)=>{
    const prefix=inst.slice(previous,lo),body=inst.slice(lo,hi+1);
    const plan=v.paths[i],accum=new Map(),reuse=Array(8).fill(0);
    previous=hi+1;
    assert.equal(sha(JSON.stringify(body)),plan.body);
    const memory=prefix.filter(s=>s.includes('LDG.'));
    const w=memory.filter(s=>s.includes('.128.')).length;
    const pred=memory.filter(s=>s.startsWith('@'));
    assert.deepEqual(plan.memory,[w,memory.length-w,pred.length]);
    if(pred.length){
      const test=pred[0].split(' ')[0];
      assert.equal(pred.filter(x=>x.includes('.128.')).length,2);
      assert(pred.every(x=>x.startsWith(test+' ')));
      assert(prefix.some(x=>x.includes('ISETP.GE.U32.AND '+test.slice(1)+',')&&x.includes('0x27d80,')));
    }
    let idx=0;
    for(const s of body){
      assert(!/(?:LDG|STG|LDL|STL)\./.test(s));
      if(!s.includes('OMMA.'))continue;
      const token=s.match(/^OMMA\.SF\.SP\.168128\.F32\.E2M1\.E2M1\.E8\.4X (.+)$/);
      assert(token);const operands=token[1].split(', ');
      const acc=operands[0];assert.equal(operands[3].split('.')[0],acc);
      if(!accum.has(acc))accum.set(acc,[]);
      accum.get(acc).push(idx++);
      operands.forEach((x,k)=>{if(x.endsWith('.reuse'))reuse[k]++});
    }
    assert.equal(idx,6*(key==='H'?64:+key.match(/\d+/)[0]));
    assert.equal(accum.size,6);
    const intervals=[];
    for(const positions of accum.values()){
      assert.equal(positions.length*6,idx);
      positions.forEach((j,h)=>intervals.push((positions[h+1]??positions[0]+idx)-j));
    }
    assert.deepEqual(reuse,plan.reuse);
    assert.deepEqual([Math.min(...intervals),Math.max(...intervals)],plan.gaps);
    assert.equal(body.filter(s=>s==='WARPSYNC.ALL').length,plan.sync);
    assert.equal(body.filter(s=>s.startsWith('MOV ')).length,plan.move);
    assert.equal(prefix.filter(s=>s.startsWith('OMMA.')).length,12);
  });
}
function staticCheck(){
  assert.equal(Object.keys(q.rows).length,49);
  for(const [k,v] of Object.entries(q.rows)){
    const match=k.match(/^(block|u)(16|32|64)d(0|1)(r|s)(0|1)o(012345|031425)$/);
    const uniform=k.startsWith('block'),warp=k.startsWith('u');
    if(k!=='H'){assert(match);assert.equal(match[4],uniform?'r':'s');}
    const u=match?Number(match[2]):64,copy=!match||match[3]==='1';
    assert.equal(v.reg,62+(warp&&!copy?1:0));
    assert.equal(v.paths.length,k==='H'?1:3);
    v.paths.forEach((p,i)=>{
      let t=k==='H'?2:i;
      assert.deepEqual(p.memory,[[5,3,0],[5,4,0],[7,5,k.includes('r1o')?3:0]][t]);
      if(copy)assert.deepEqual(p.gaps,[6,6]);
      assert.equal(p.move,copy?0:t===1?2:1);
      assert.equal(p.sync,+warp);
      assert.equal(p.instructions,u*6+5+p.sync+p.move);
    });
  }
  assert.equal(q.rows.H.source,sha(read('six_scale_h.cu')));
  for(const [file,tag,marks] of [['mosaic6.cu','031425',[191,128,64]],['mosaic_ref.cu','012345',[0,0,0]]]){
    const v=q.rows['block64d1r1o'+tag];
    assert.equal(sha(read(file)),v.source);assert.deepEqual(v.paths.map(t=>t.reuse[2]),marks);
  }
  const expected=['u64d1s0','u64d1s1','block64d1r0','block64d1r1'].flatMap(k=>['012345','031425'].map(y=>q.rows[k+'o'+y].source));
  assert.deepEqual(expected,q.cpu.units);
}
shapeBounds();geometry();staticCheck();const lines=cpuRows();
if(process.argv.length>2){
  assert.equal(process.argv.length,4);
  const zip=require('node:zlib').gunzipSync(fs.readFileSync(process.argv[2]));
  assert.equal(sha(zip),q.archive);
  const raw=JSON.parse(zip);
  assert.deepEqual(Object.keys(q.rows).sort(),Object.keys(raw).sort());
  for(const [k,v] of Object.entries(raw))compileCheck(k,v);
  assert.deepEqual(fs.readFileSync(process.argv[3],'ascii').trim().split(/\r?\n/),lines);
  console.log('Verified all 49 disassemblies and host tests.');
}
console.log('Six fragments, geometric minima',m.bound.bound,'widths',q.plan.map(z=>z.threads),'static only.');
