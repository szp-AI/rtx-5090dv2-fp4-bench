'use strict';
// Independent enumeration. Direct construction of the panel, descriptors and FP32 words.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {strict:assert}=require('node:assert');
const read=name=>fs.readFileSync(path.join(__dirname,name));
const hash=x=>crypto.createHash('sha256').update(x).digest('hex');
const q=JSON.parse(read('scale_trace.json'));
assert.equal(process.argv.length,2);
assert.equal(q.device,false);assert.equal(q.timed,false);
assert.equal(q.h,hash(read('six_scale_h.cu')));
assert.equal(q.h,'bc2a4efd7f0787ba62365d24b7ebe2d376ead10268c45ed7264980af2c81bda3');
const N=510*4, P=N*(N+1)/2;
function legacy(){
  const alphabet=[-20,-19,-17,-16,-11,-10,-8,-7,7,8,10,11,16,17,19,20];
  const codes=[];
  for(let m=0;m<510;m++)for(let k=0;k<4;k++){
    const low=4*(m%4)+k,mid=k^((m>>2)&15),hi=k^(m>>6);
    codes.push([low,mid,hi,low^mid^hi].map(x=>alphabet[x]));
  }
  assert.equal(hash(JSON.stringify(codes)),q.old.series);
  assert.equal(q.old.series,'6c22742cba1b2108aa726a1d43e1b0d06dc951df76cad0c63474dd07b37a4b00');
  assert.equal(q.old.source,'51b59415060b98ffa5596ac4a73748adc4ce3cb51ee3e572c72a29803ab33130');
  // Base 100, most significant first. No dependence on ternary packing.
  const v=codes.map(row=>row.reduce((a,e)=>a*100+e+20,0));
  const tally=new Map();
  for(let i=N-1;i>=0;i--)for(let j=0;j<=i;j++){
    const s=v[i]+v[j];tally.set(s,(tally.get(s)||0)+1);
  }
  assert.equal(q.old.target_classes,N);
  for(const k of v)assert.equal(tally.get(k*2),1);
  const bins=new Map();
  for(const n of tally.values())bins.set(n,1+(bins.get(n)||0));
  assert.deepEqual([...bins].sort((a,b)=>a[0]-b[0]),q.old.frequencies);
  assert.equal(tally.size,q.old.classes);
  assert.equal(P-bins.get(1),q.old.collided_pairs);
  assert.equal(Math.max(...bins.keys()),q.old.max_class);
  assert.equal(tally.get(v[0]+v[1103]),512);
  for(const [a,b] of [[0,1103],[1,1102]])assert.deepEqual(codes[a].map((x,i)=>x+codes[b][i]),q.old.example);
}
function generate(){
  const all=[];
  for(let shift=0;shift<47;shift++)for(let x=0;x<47;x++){
    const y=(7*x+shift)%47;
    const u=((x-y)*(x+y)+47*47)%47,v=((x+y)**2-x*x-y*y)%47;
    all.push([x,y,u,v,(x+y+u+v)%47]);
  }
  const table=[],used=new Set();
  for(let p=0;p<510;p++){
    const slots=[[],[],[],[],[]];
    const sums=slots.map(()=>new Set());
    for(let k=0;k<4;k++){
      let pick=false;
      for(const candidate of all){
        if(used.has(candidate))continue;
        if(!candidate.every((x,d)=>!slots[d].includes(x)&&[x,...slots[d]].every(y=>!sums[d].has((x+y)%47))))continue;
        pick=true;used.add(candidate);
        candidate.forEach((x,d)=>{
          slots[d].push(x);
          for(const y of slots[d])sums[d].add((x+y)%47);
        });
        table.push(candidate.map(x=>x-23));
        break;
      }
      assert(pick);
    }
    for(const s of sums)assert.equal(s.size,10);
  }
  assert.equal(hash(JSON.stringify(table)),q.current.labels);
  assert.equal(table.length,N);
  for(let d=0;d<5;d++){
    const v=table.map(r=>r[d]);assert.deepEqual([Math.min(...v),Math.max(...v)],q.current.coordinate_range[d]);
  }
  return table;
}
function checkProjection(table){
  const seen=new Uint8Array(47**4);
  for(let drop=0;drop<5;drop++){
    const cols=[0,1,2,3,4].filter(d=>d!==drop);
    let n=0;
    for(let i=0;i<N;i++)for(let j=0;j<=i;j++){
      let v=0;
      for(const c of cols)v=v*47+(46+table[i][c]+table[j][c])%47;
      if(seen[v]&(1<<drop))throw Error('repeated four-coordinate projection');
      seen[v]|=1<<drop;n++;
    }
    assert.equal(n,P);
  }
  for(const [j,a,b] of [[0,0,1103],[1,1,1102]])assert.deepEqual(table[a].map((x,i)=>x+table[b][i]),q.current.examples[j]);
  assert.equal(q.current.classes,P);
  assert.equal(q.current.positions,N);assert.equal(q.current.panels,510);
  assert.equal(q.current.coordinates,5);assert.equal(q.current.distinct_within_panel,10);
}
const mask=[4,8,12,9,13,14],B=[0x22222222,0x11111111,0xaaaaaaaa,0x99999999];
const words=510*8192,len=words*4;
const good=Buffer.alloc(len),bad=Buffer.alloc(len);
function input(rot){
  const panel=Buffer.alloc(510*24576);
  for(let p=0;p<510;p++){
    const offset=p*24576;
    panel.fill(0x22,offset,offset+4096);
    for(let tile=0;tile<8;tile++)for(let lane=0;lane<32;lane++){
      const c=tile*8+(lane>>2),stripe=(p+c+tile+rot)&3,sign=((p>>2)+(c>>1))&3;
      panel.writeUInt32LE(B[sign],offset+4096+tile*512+lane*16+stripe*4);
    }
  }
  return hash(panel);
}
function desc(table,d){
  const v=Buffer.alloc(36*510);
  for(let p=0;p<510;p++){
    for(let i=0;i<8;i++)v.writeUInt32LE(0x11111111*mask[(p+i)%6],p*36+i*4);
    for(let i=0;i<4;i++)v[36*p+32+i]=127+table[p*4+i][d];
  }
  return hash(v);
}
function direct(table,t,d,full){
  let changed=0;const seen=new Uint8Array(words);
  // Enumerate actual warp fragment output coordinates in H.
  for(let w=0;w<5440;w++)for(let frag=0;frag<6;frag++){
    const b=Math.floor(w/32)*3,z=w%32;
    const p=b+(frag>=4 ? 2 : (z>>4));
    const ir=frag>=4 ? (z>>2) : 2*((z>>2)&3)+(frag>>1),ic=2*(z&3)+(frag&1);
    for(let j=0;j<8;j++){
      const col=ic*8+j,k=(p+ic+col+t)&3,sign=((p>>2)+(col>>1))&3;
      const v=table[4*p+k][d],a=frag===2||frag===3 ? table[4*(b+2)+k][d] : v;
      const exp=127+(full?20:5)-(sign&1),hi=sign>1?0x80000000:0;
      const x=hi+(exp+2*v)*8388608,y=hi+(exp+a+v)*8388608;
      for(let i=0;i<16;i++){
        const ix=p*8192+(ir*16+i)*64+col;
        if(seen[ix]++)throw Error('double write');
        good.writeUInt32LE(x,ix*4);bad.writeUInt32LE(y,ix*4);
      }
      if(x!==y)changed+=16;
    }
  }
  assert(!seen.includes(0));
  return [hash(good),hash(bad),changed];
}
legacy();const tab=generate();checkProjection(tab);
assert.equal(q.cases.length,20);assert.equal(q.words,40*words);
for(let t=0;t<4;t++){
  const x=input(t);
  for(let d=0;d<5;d++){
    const [s,y,a]=direct(tab,t,d,false),[l,z,b]=direct(tab,t,d,true);
    assert.equal(a,b);
    assert.deepEqual(q.cases[5*t+d],{rot:t,coord:d,hashes:[x,desc(tab,d),s,y,l,z],changed:a});
  }
}
assert.deepEqual(q.tests,{positive:96,rejections:15});
console.log('CPU-only check',q.old.classes,P,'pairs x 5 projections,',q.words,'reference and simulated fault words each');
