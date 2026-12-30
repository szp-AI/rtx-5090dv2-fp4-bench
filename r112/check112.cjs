'use strict';
// Independent time inequalities and cyclic byte schedules. No device API is opened.
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict');
const z=require('node:zlib'),hash=require('node:crypto'),os=require('node:os');
const folder=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r106'))?'..':'../release');
const bytes=f=>fs.readFileSync(path.join(__dirname,f));
const raw=(dir,f)=>fs.readFileSync(path.join(folder,dir,f));
const calc=()=>hash.createHash('sha256'),sha=x=>calc().update(x).digest('hex');
const locks={r74:'9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2',
 r104:'f60085cf91413e4281de8f88ba9da5bb7389e43586442c0d23141d12dc941bab',
 r106:'eec1f5f398c7a77feb3ed2518ddc8408e5ee0a6d4892a8d066a10533bcbdb4a8'};
for(const [dir,key] of Object.entries(locks)){
 const list=raw(dir,'SHA256SUMS');ok.equal(sha(list),key);
 for(const line of list.toString().trim().split('\n')){
   const [h,file]=line.split('  ');ok.equal(path.basename(file),file);ok.equal(sha(raw(dir,file)),h);
 }
}
const s=require(path.join(folder,'r106/check106.cjs')).plan();
const B=16711680,W=B/4,U=B/30,P=16384,M=[0,1,3,6];
function enc(v){
 if(typeof v==='bigint')return String(v);
 if(Array.isArray(v))return '['+v.map(enc).join(',')+']';
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+enc(v[k])).join(',')+'}';
 return JSON.stringify(v);
}
function fraction(n,d){
 ok(d>0n);let a=n<0n?-n:n,b=d;while(b)[a,b]=[b,a%b];return [n/a,d/a];
}
function strips(rot,m){
 const out=Array.from({length:30},()=>[]);
 if(m)for(let x=0;x<30;x++){
    const j0=(x+210-7*rot)%30;
    for(let rep=0;rep<m;rep++){
      const j=(j0+30-rep*30/m)%30;out[j][rep]=x;
    }
 }
 ok(out.every(row=>row.length===m&&new Set(row).size===m));return out;
}
function sizes(m){return 60*P+B*m}
function schedule(rot,m){
 const a=strips(rot,m),v=[];
 for(let j=0;j<30;j++){
    let first=j*(2*P+m*U);
    v.push([j,0,first,P],[j,P+B,first+P,P]);
    for(let k=0;k<m;k++)v.push([j,P+a[j][k]*U,first+2*P+k*U,U]);
 }
 return v;
}
function verify(){
 const p=JSON.parse(raw('r104','prefix104.json')),d=JSON.parse(raw('r74','analysis74.json')).duration;
 const a=s.args.c31,prefix=a.map((_,j)=>a.slice(0,j+1).reduce((t,b)=>t+b[0],0)/8);
 ok.equal(a.length,31);ok.equal(prefix[30],4096);
 ok.equal(p.strongest_setup_margin,31);ok.equal(d.ready,true);
 const budget=BigInt(s.ops),goal=3352000n;
 const high=BigInt(p.projected.find(x=>x.n===31).combined_ns[1]);
 const spare=fraction(budget-goal*high,30n*goal);
 const med=d.stages[4][2]/2,observed=12552120+B+4*P;
 const folds={};
 for(const m of M){
    const plans=Array.from({length:30},(_,i)=>schedule(i,m));
    const grid=new Uint8Array(900);
    for(const rows of plans.slice(0,6))for(const [j,src,at,n] of rows)if(n===U)grid[j*30+(src-P)/U]++;
    const count=Array.from(new Set(grid)).sort((a,b)=>a-b).map(x=>[x,grid.filter(y=>y===x).length]);
    const cost=fraction(BigInt(med)*BigInt(sizes(m)),BigInt(30*observed));
    const room=fraction(spare[0]*cost[1]-cost[0]*spare[1],spare[1]*cost[1]*BigInt(m+2));
    folds[m]={per_word:m,repeatable_steps:grid.filter(x=>x>0).length/30,one_shot_checks:m*W,
       one_shot_unchecked:(30-m)*W,hits_per_step_and_strip:count,plan:sha(enc(plans)),bytes:sizes(m),
       calls:30*(2+m),linear_ns_per_boundary:cost,room_ns_per_copy:room};
 }
 const obj={frozen:locks,source:sha(bytes('taps112.py')),work:s.ops,words:W,device_run:false,measured_gain:null,
  observed_return_bytes:observed,observed_median_ns:med,idealized_left_ns_per_boundary:spare,folds,
  program:s.arms[s.keys.c31].image,outputs:s.outputs.slice(1),arguments:a,prefix,guard:P,strips:30,
  panels_per_strip:17,output_bytes:B,returned_prefix_bytes:U};
 ok.equal(enc(obj)+'\n',bytes('layout112.json').toString());
 return obj;
}
function checkInputs(plan){
 const q=JSON.parse(bytes('prefix112.json'));
 ok.equal(q.device,false);ok.equal(q.layout,sha(bytes('layout112.json')));ok.equal(q.source,sha(bytes('prefix112.py')));
 ok.equal(q.count,8);ok.equal(q.results.length,8);ok.equal(q.prefix_words,8*31*W);
 ok.equal(q.prefix_bytes,8*M.reduce((t,m)=>t+sizes(m),0));
 for(const [i,res] of q.results.entries()){
   ok.equal(res.index,i+1);ok.equal(res.rotation,(i+28)%30);ok.equal(res.bound,2**23);
   ok.equal(res.prefix.length,31);ok.equal(new Set(res.prefix).size,31);ok.equal(res.prefix.at(-1),plan.outputs[i]);
   ok.deepEqual(Object.keys(res.returned),M.map(String));
 }
 return q;
}
async function stream(plan,q){
 ok.equal(os.endianness(),'LE');
 const rl=require('node:readline').createInterface({input:process.stdin,crlfDelay:Infinity});
 let index=0;
 for await(const line of rl){
   const [i,coded]=line.split(' '),row=q.results[index];ok.equal(Number(i),index+1);
   const y=z.gunzipSync(Buffer.from(coded,'base64'),{maxOutputLength:B});
   ok.equal(y.length,B);ok.equal(sha(y),plan.outputs[index]);
   const unit=new Int32Array(W),yf=new Float32Array(y.buffer,y.byteOffset,W);
   let nonzero=0;
   for(let x=0;x<W;x++){
      unit[x]=yf[x]/4096;ok.equal(yf[x],unit[x]*4096);
      nonzero+=Number(unit[x]!==0);
   }
   ok.equal(row.nonzero,nonzero);
   const sums=new Float32Array(W),v=Buffer.from(sums.buffer),pad=Buffer.alloc(P,0x96);
   const readers=M.map(m=>({m,x:strips(row.rotation,m),d:calc()}));
   for(let j=0;j<31;++j){
      const inc=plan.arguments[j][0]/8;
      for(let x=0;x<W;x++)sums[x]+=unit[x]*inc;
      ok.equal(sha(v),row.prefix[j]);
      if(j<30)for(const r of readers){
         r.d.update(pad).update(pad);
         for(const id of r.x[j])r.d.update(v.subarray(id*U,(id+1)*U));
      }
   }
   for(const r of readers)ok.equal(r.d.digest('hex'),row.returned[r.m]);
   index++;
 }
 ok.equal(index,8);console.log('CPU prefix words',q.prefix_words,'return bytes',q.prefix_bytes);
}
if(require.main===module){
 const q=verify(),r=checkInputs(q);
 if(process.argv[2]==='--pipe')stream(q,r).catch(e=>{console.error(e);process.exitCode=1});
 else {ok.equal(process.argv.length,2);console.log('CPU plans',r.count,'schedules',M.length*30)}
}
module.exports={verify,checkInputs,enc,schedule,sizes,strips,sha};
