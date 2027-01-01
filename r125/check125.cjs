'use strict';
// Rebuild the supporting planes, enumerate all competitors and synthesize the exact physical byte streams.
const fs=require("node:fs"),path=require("node:path"),A=require("node:assert/strict"),crypto=require("node:crypto");
const list=(n,fn)=>Array.from({length:n},(_,i)=>fn(i));
const sha=v=>crypto.createHash("sha256").update(v).digest("hex");
const data=JSON.parse(fs.readFileSync(path.join(__dirname,"vectors125.json")));
const {geometry:g}=data;
A.equal(g.device,false);
A.deepEqual([g.positions,g.coordinates],[4177920,4]);
A.equal(g.row.count*g.col.count,g.positions);
const gcd=(a,b)=>b?gcd(b,a%b):a;
const base=1n<<120n;
function axis(row){
  const cfg=row?g.row:g.col,d=row?20:14,h=row?6:4,f=1<<h;
  const dir=[];
  for(let sum=2;sum<=d;sum++){
    for(let q=1;q<sum;q++)if(gcd(q,sum)===1)dir.push([q,sum-q]);
  }
  dir.sort(([q,p],[r,s])=>s*q-p*r);
  const points=[[128,row?1000:435]];
  for(const [x,y] of dir)points.push([points.at(-1)[0]+x,points.at(-1)[1]-y]);
  A.deepEqual(points.at(-1),[row?1000:435,128]);
  dir.unshift([1,f]);dir.push([f,1]);
  const grid=[];
  for(let j=0;j<(row?17:30);j++){
    const e=h*(j-(row?8:15));
    const plus=1n<<BigInt(60+e),minus=1n<<BigInt(60-e);
    for(let i=0;i<points.length;i++){
      const [x,y]=points[i],[q,p]=dir[i],[s,r]=dir[i+1];
      grid.push([x,y,e,BigInt(x)*plus,BigInt(y)*minus,BigInt(p+r)*minus,BigInt(q+s)*plus]);
    }
  }
  const serialized="["+grid.map(x=>"["+x.join(",")+"]").join(",")+"]";
  A.equal(sha(serialized),cfg.vectors);
  let n=0,largest=0n,margin=null,weak;
  for(let i=0;i<grid.length;i++){
    const [,,,x,y,a,b]=grid[i];
    const z=a*x+b*y;
    A(z<=85000n*base);
    if(z>largest)largest=z;
    for(let j=0;j<grid.length;j++)if(i!==j){
      const t=grid[j],loss=a*t[3]+b*t[4]-z;
      if(loss<base)throw Error("Nonseparating support");
      if(!margin||loss*margin[1]<z*margin[0]){
        margin=[loss,z];weak=i;
      }
      n++;
    }
  }
  A.equal(n,cfg.pairs);A.equal(weak,cfg.worst);A.equal(largest,base*BigInt(cfg.normal_upper));
  A.equal(margin[0]*BigInt(cfg.min_margin[1]),margin[1]*BigInt(cfg.min_margin[0]));
  A.deepEqual([grid[0][2],grid.at(-1)[2]],cfg.exponents);
  return grid;
}
const rowBank=axis(true),colBank=axis(false);
for(let i=0;i<4;i++){
  const s=4<<i,depth=i+2,k=BigInt(85000*s),a=16777216n;
  const den=k*a**BigInt(depth),num=(k+1n)*(a-1n)**BigInt(depth);
  A(num>den);
  A.deepEqual(g.checks[i],{parts:s,height:depth,steps:65536/s,leaf_units:65536000/s,
    margin_ppb:Number((num-den)*1000000000n/den)});
}
// Find the lexicographically greatest legal code recursively by selecting each digit from the left.
const twice=[0,1,2,3,4,6,8,12],weight=i=>i<30?6:1;
const suffix=Array(35);
suffix[34]=new Set([0]);
for(let i=33;i>=0;i--){
  const s=suffix[i]=new Set();
  for(let c=1;c<=7;c++){
    const x=twice[c]*weight(i)/2;
    if(Number.isInteger(x))for(const r of suffix[i+1])s.add(r+x);
  }
}
const code=list(1001,v=>{
  if(v<128)return;
  const t=[];
  for(let i=0;i<34;i++){
    for(let c=7;c>=1;c--){
      let x=twice[c]*weight(i)/2;
      if(!suffix[i+1].has(v-x))continue;
      v-=x;t.push(c);break;
    }
  }
  A.equal(v,0);A.equal(t.length,34);return t;
});
function synth(k){
  A.equal(require("node:os").endianness(),"LE");
  const x=new Uint32Array(510*3*16*32*4),meta=new Uint32Array(510*9);
  const short=new Float32Array(g.positions),long=new Float32Array(g.positions);
  const row=k<2,component=k%2;
  let lo=Infinity,hi=-Infinity;
  for(let panel=0;panel<510;panel++){
    const bank=row?rowBank:colBank,i=row?128*(panel%17):64*Math.floor(panel/17);
    const e=bank[i][2]*(component?-1:1);
    A(e%2===0&&Math.abs(e)<=60);
    meta.fill(0x44444444,panel*9,panel*9+8);
    meta[panel*9+8]=(127+e/2)*0x01010101;
    const c=2**e;
    for(let q=0;q<8192;q++){
      const target=bank[i+(row?(q>>6):q%64)][component],off=panel*8192+q;
      short[off]=2*c*target;long[off]=65536*c*target;
      lo=Math.min(lo,target);hi=Math.max(hi,target);
    }
    for(let p=0;p<3;p++)for(let f=0;f<16;f++){
      const left=f<8,n=left?64:128,m=left?4:8;
      const packed=p?4:8;
      for(let lane=0;lane<32;lane++)for(let reg=0;reg<4;reg++){
        const u=(left?16*f+8*(reg%2):8*(f-8))+(lane>>2);
        const select=row===left?code[bank[i+u][component]]:null;
        let word=0;
        for(let j=0;j<packed;j++){
          let r=packed*(4*(left?(reg>>1):reg)+lane%4)+j;
          if(p){
            r+=(p-1)*n/2;
            r=Math.floor(r/m)*m+2*(r%(m/2))+(r%m>=m/2?1:0);
          }
          const t=left?r:(r%8<4?4*Math.floor(r/8)+r%8:64);
          const digit=t<34?(select?select[t]:t<30?7:2):(left?2:0);
          word|=digit<<(p?8*j+2:4*j);
        }
        x[(((panel*3+p)*16+f)*32+lane)*4+reg]=word;
      }
    }
  }
  const hashes=[x,meta,short,long].map(v=>sha(Buffer.from(v.buffer)));
  A.deepEqual({k,lo,hi,hashes},data.inputs[k]);
}
for(let k=0;k<4;k++)synth(k);
console.log("Verified",g.row.pairs+g.col.pairs,"ordered position pairs and all 16 physical input and reference digests");
