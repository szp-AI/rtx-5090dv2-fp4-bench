'use strict';
// Rebuild both the R40 wire image and final FP32 values without any native benchmark code.
// Only the rehearsal positions are accessed. These are host checks, with no device timing.
const fs=require('node:fs'), path=require('node:path'), A=require('node:assert/strict');
const H=()=>require('node:crypto').createHash('sha256');
const sha=x=>H().update(x).digest('hex');
const read=x=>fs.readFileSync(path.join(__dirname,x));
const root=fs.existsSync(path.join(__dirname,'../r107'))?'../':'../release/';
const file=x=>JSON.parse(read(x));
const sorted=u=>[...new Set(u)].sort((a,b)=>a-b);
const vec=(n,f)=>Array.from({length:n},(_,i)=>f(i));
const buf=v=>Buffer.from(v.buffer,v.byteOffset,v.byteLength);
const M=510, W=M*8192, STRIP=W/30, PAD=16384, guard=[0x96,0x69], F=[0,1,3,6];
A.equal(require('node:os').endianness(),'LE');
const pins={r107:'8b903a79e63ae64c95d1849681aa1c07bb023568d6088b9d3a936022c3b3ee55',
            r112:'17ca4e0cc840baaf00e33891dc7e24463c1488f9f589e503bb14a22f3b8ec883'};
for(const [which,key] of Object.entries(pins)){
  const prefix=root+which+'/', sum=read(prefix+'SHA256SUMS');
  A.equal(sha(sum),key);
  for(const line of String(sum).trim().split('\n')){
    const [h,f]=line.split('  ');
    A(/^[A-Za-z0-9._-]+$/.test(f));
    A.equal(sha(read(prefix+f)),h);
  }
}
// Recreate the two finite synthetic weight tables using their public integer
// seeds. Each uniform choice among four values takes the two leading bits
// of the first MT word in one 53-bit sample.
function weights(seed){
  A(Number.isSafeInteger(seed)&&seed>=0&&seed<2**32);
  const x=new Uint32Array(624),scramble=(a,m)=>Math.imul(a^(a>>>30),m);
  x[0]=19650218;
  for(let j=1;j<624;j++)x[j]=scramble(x[j-1],1812433253)+j;
  let i=1;
  for(let round=0;round<2;round++){
    for(let k=0;k<(round?623:624);k++){
      const a=scramble(x[i-1],round?1566083941:1664525);
      x[i]=(x[i]^a)+(round?-i:seed);
      i++;
      if(i===624){x[0]=x[623];i=1}
    }
  }
  x[0]=0x80000000;
  const w=[];
  for(let j=0;j<256;j++){
    const y=(x[j]&0x80000000)|(x[j+1]&0x7fffffff);
    x[j]=x[(j+397)%624]^(y>>>1)^((y&1)?0x9908b0df:0);
    if(j%2)continue;
    let t=x[j];
    t^=t>>>11;t^=(t<<7)&0x9d2c5680;t^=(t<<15)&0xefc60000;t^=t>>>18;
    w.push([-2,-1,1,2][t>>>30]);
  }
  return [w.slice(0,64),w.slice(64)].map(row=>{
    if(row.filter(x=>Math.abs(x)===2).length%2===0)row[63]=Math.abs(row[63])===2?1:-2;
    return row;
  });
}
function walsh(row){
  const a=[...row];
  for(let offset=1;offset<64;offset*=2){
    for(let x=0;x<64;x++)if((x&offset)===0){
      const b=a[x],c=a[x+offset];
      a[x]=b+c;a[x+offset]=b-c;
    }
  }
  return a;
}
function parity(k){
  let s=0;
  for(let i=0;i<6;i++)s^=(k>>i)&1;
  return s;
}
const chi=vec(64,r=>Uint8Array.from(vec(64,v=>parity(r&v))));
const slots=vec(64,i=>i).filter(i=>i>=6&&i!==8&&i!==16&&i!==32);
A.equal(slots.length,55);
const mask=2**26-1;
function signs(z,domain) {
  const a=(Math.imul(z,domain*2+3)+domain*153973)&mask;
  const b=(Math.imul(a^0x2345678,0x183def1)+domain)&mask;
  const out=new Uint8Array(64);
  out[5]=1;
  for(let k=0;k<26;k++){out[slots[k]]=(a>>>k)&1;out[slots[26+k]]=(b>>>k)&1}
  for(let k=0;k<3;k++)out[slots[52+k]]=parity(a>>>(6*k));
  return out;
}
const code=[4,8,12,9,13,14];
const pair=vec(6,h=>vec(8,b=>2*((code[b<4?h:5-h]>>(b&2))&3)+(b&1)));
for(const row of pair) A.deepEqual(sorted(row),vec(8,i=>i));
const deck=file(root+'r107/decks107.json').decks;
A.equal(deck.length,2);
const seeds=deck.map(r=>{
  const p=r.plan;
  A.equal(p.native_source,sha(read(root+'r40/host.c')));
  A.equal(p.host_source,sha(read(root+'r40/engine.py')));
  const w=weights(p.seed),s=w.map(walsh),[left,right]=s.map(t=>sorted(t.map(Math.abs)));
  return {w,s,nonce:p.nonce,source:r.manifest,left,right,absolute:sorted([...left,...right])};
});
function schedule(d){
  const inputs=seeds.map(({w,source,left,right,absolute})=>({weights:w,source,left,right,absolute}));
  const absolute=sorted(inputs.flatMap(x=>x.absolute));
  const signed=a=>sorted(a.flatMap(v=>[-v,v]));
  const units=vec(30,j=>Math.floor((j+1)*4096/31));
  const pattern=(a,f)=>buf(Float32Array.from(signed(a),v=>v*4*f));
  const free=a=>{
    const o=new Set(guard);
    for(const f of units)for(const x of pattern(a,f))o.add(x);
    return vec(256,i=>i).filter(x=>!o.has(x));
  };
  const unused=free(absolute);
  A.equal(absolute.length,17);A.equal(absolute.at(-1),41);
  A.equal(unused.length,14);A.equal(unused[0],17);A.deepEqual(free(vec(64,i=>i*2+1)),[]);
  A.deepEqual(d,{locks:pins,inputs,absolute,unused,units,token:17,
    end_markers:guard,hardware:false,requires_observed_output:false,shots:172160,
    all_odd_has_common_byte:false,intermediate_words:W*30,
    per_step:units.map(k=>sha(pattern(absolute,k))),possible_final:signed(absolute).map(x=>x*16384),
    return_sizes:F.map(m=>60*PAD+m*W*4)});
}
const y=new Float32Array(W),wire=new Uint32Array(M*(6144+9));
function regenerate(d,id){
  wire.fill(0x11111111);
  const {nonce,w,s}=seeds[d];
  for(let m=0;m<M;m++){
    const z=(Math.imul(id*M+m,0x15739b1)+nonce)&mask;
    const h=(m+id)%6, base=m*6144, md=M*6144+9*m, col=signs(z,3);
    const bsign=[new Uint8Array(64),new Uint8Array(64)];
    wire[md+8]=0x7f7f7f7f;
    for(let a=0;a<2;a++){
      const basis=signs(z,1+a),row=signs(z,4+a),shift=(z>>>(a*6))&63;
      for(let l=0;l<4;l++)wire[md+4*a+l]=code[a?5-h:h]*0x11111111;
      for(let k=0;k<64;k++)bsign[a][k]=basis[k]^Number(w[a][k]<0)^chi[shift][k];
      for(let u=0;u<64;u++){
        const r=64*a+u, at=base+128*(r>>4)+16*(r&7)+((r>>3)&1);
        const dst=m*8192+r*64;
        for(let v=0;v<64;v++) {
          const negative=row[u]^col[v]^(a&&((v&3)===3));
          y[dst+v]=s[a][u^v^shift]*(negative?-16384:16384);
        }
        for(let j=0;j<8;j++){
          let val=0,lo=0,hi=0;
          for(let e=0;e<8;e++){
            const k=j*8+e, x=1+8*(basis[k]^chi[u][k]^row[u]);
            val|=x<<(4*e);
            const sh=2+8*((e&1)*2+((e>>1)&1));
            if(e<4)lo|=x<<sh;else hi|=x<<sh;
          }
          wire[at+4*(j&3)+2*(j>>2)]=val;
          const alt=at+2048*(1+(j>>2))+8*(j&1)+(j&2);
          wire[alt]=lo;wire[alt+4]=hi;
        }
      }
    }
    for(let v=0;v<64;v++){
      const at=base+1024+16*v;
      for(let j=0;j<16;j++){
        let val=0;
        for(let e=0;e<8;e++){
          const a=e>>2,k=4*j+(e&3);
          const flip=chi[v][k]^col[v]^bsign[a][k]^(a&&((v&3)===3));
          const nib=Math.abs(w[a][k])+8*flip;
          val|=nib<<(pair[h][e]*4);
        }
        wire[at+4*(j&3)+(j>>2)]=val;
        const alt=at+2048*(1+(j>>3))+8*(j&1)+((j&7)>>1);
        wire[alt]=(val&0x0f0f0f0f)<<2;wire[alt+4]=((val>>>4)&0x0f0f0f0f)<<2;
      }
    }
  }
  return [sha(buf(wire)),sha(buf(y))];
}
// Compute the longest common byte windows on actual six-slot reuse.
const ref=file(root+'r114/timing114.json').rows;
const views=Array.from({length:6},()=>null),output_windows_26=[];
let pairs=0,old_descriptor_equal=0,compared_bytes=0;
A.equal(ref.length,64);
for(let i=0;i<64;i++){
  const d=(i>>4)&1,id=(i>>5)*16+(i&15),slot=i%6;
  A.deepEqual(regenerate(d,id),[ref[i].input,ref[i].final]);
  const record=buf(wire).subarray(510*6144*4),final=buf(y),before=views[slot];
  A.equal(record.length,18360);
  if(before){
    pairs++;
    if(before.meta.equals(record))old_descriptor_equal++;
    let run=0;
    for(let p=0;p<final.length;p++){
      if(final[p]!==before.out[p])run=0;
      else if(++run===26)output_windows_26.push([i-6,i,p-25]);
      else if(run>26)throw Error('longer run');
    }
  }
  views[slot]={meta:Buffer.from(record),out:Buffer.from(final)};
  compared_bytes+=4*PAD+wire.byteLength+y.byteLength;
}
for(let b=0;b<256;b++)A.notEqual(b,b^255);
A.deepEqual(file('memory115.json'),{compared_bytes,hardware:false,old_descriptor_equal,output_windows_26,
  pairs,unchanged_after_complement:0,verified:64});
console.log('R115 matching descriptor regions',old_descriptor_equal,pairs,'longest runs',output_windows_26.length);
