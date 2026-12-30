'use strict';
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict');
const digest=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const read=k=>fs.readFileSync(path.resolve(__dirname,k)),get=k=>JSON.parse(read(k));
const root=fs.existsSync(path.resolve(__dirname,'../r91'))?'../r91/':'../release/r91/';
const R91='eb5e1503538ebb447914cfff5e1712af300bede14f4d4d1373fd7baed237a626';
ok.equal(digest(read(root+'SHA256SUMS')),R91);
ok.equal(digest(read(root+'sign91.json')),'843ba6f3c1f461f98d04ffe8b1fff7115b075adc7cb0abef877db9a32370c4d1');
const F=new Set(get(root+'sign91.json').positive);
const tags=['q0','c8x64','m2l','m2h','m2e','m4l','m4h','m4e'],sizes=[64,128,256];
const ticks=['wall_ns','inside_ns','event_ns'];
const rng=n=>Array.from({length:n},(_,i)=>i),bits=n=>n.toString(2).replaceAll('0','').length;
const bin=[[1n]];
for(let n=1;n<=144;n++){
  const v=bin[n-1];
  bin.push(rng(n+1).map(i=>(v[i-1]||0n)+(v[i]||0n)));
}
const tail=(n,k)=>bin[n].slice(k).reduce((u,x)=>u+x,0n);
const pass=k=>10800n*tail(144,k)<=2n**144n;
function plans(arm,width){
  ok(tags.slice(2).includes(arm)&&sizes.includes(width));
  const schedule=[];
  for(let i=0;i<6;i++)for(let j=0;j<48;j++){
    const r=j>>1,b=(r+i+j%2)%2,flip=(r+(i>>1)+b)%2;
    const pair=[tags[b],arm],word=flip?'10010110':'01101001';
    const prefix=Array.from(word,d=>pair[+d]);
    for(let degree=0;degree<=2;degree++){
      ok.equal(prefix.reduce((s,v,i)=>s+i**degree*(v===arm?1:-1),0),0);
    }
    schedule.push([3+i,width,9*j,pair,prefix]);
  }
  return schedule;
}
function proof(){
  const schemes=[];
  for(const arm of tags.slice(2))for(const width of sizes){
    const groups=plans(arm,width);
    for(const probe of [0,1])for(let i=3;i<=8;i++)for(const first of [arm,tags[probe]]){
      ok.equal(groups.filter(r=>r[0]===i&&r[3][0]===tags[probe]&&r[4][0]===first).length,12);
    }
    schemes.push({arm,width,prefixes:digest(JSON.stringify(groups))});
  }
  const first_pass=rng(145).find(pass);ok.equal(first_pass,95);
  return {device:false,schemes,n:144,first_pass,family:108,denominator:String(1n<<144n),
    numerator:{94:String(tail(144,94)),95:String(tail(144,95))},alpha:[1,100],draws:288,launches:2592,
    conditions:['no anticipation','fresh fair assignment','complete probes'],decision:'all six pass',direct_effect_size_ns:null};
}
function evaluate(arm,width,rows,labels){
  ok.equal(labels.length,288);ok.equal(rows.length,2592);
  let passes=true;
  const comparison={};
  for(const b of tags.slice(0,2)){
    const times={};
    for(const t of ticks)times[t]={wins:rng(6).map(()=>0),ties:0,signed_sum_eighths:0};
    comparison[b]={times,choices:[0,0]};
  }
  for(const [m,[index,w,offset,pair,pre]] of plans(arm,width).entries()){
    const coin=labels[m];ok(coin===0||coin===1);
    const part=rows.slice(9*m,9*m+9),q=comparison[pair[0]];
    for(const [j,v] of part.entries()){
      ok.equal(v.index,index);ok.equal(v.slot,offset+j);ok.equal(v.width,w);
      ok.equal(v.tag,j===8?pair[coin]:pre[j]);
      for(const t of ticks)ok(Number.isSafeInteger(v[t])&&v[t]>0&&v[t]<2000000000);
    }
    q.choices[coin]++;
    for(const t of ticks){
      const z=q.times[t];
      const margin=part.slice(0,8).reduce((s,v)=>s+v[t]-part[8][t],0)*(coin?1:-1);
      if(margin===0)z.ties++;
      if(margin>0)z.wins[index-3]++;
      z.signed_sum_eighths+=margin;
    }
  }
  for(const q of Object.values(comparison)){
    ok.equal(q.choices[0]+q.choices[1],144);
    for(const v of Object.values(q.times)){
      v.total=v.wins.reduce((a,x)=>a+x,0);
      v.upper_numerator=String(tail(144,v.total));v.passes=pass(v.total);
      passes=passes&&v.passes;
    }
  }
  return {width,arm,comparison,passes};
}
function fixture(kind){
  const labels=[],rows=[],counts={q0:0,c8x64:0};
  let hist=0o123;
  for(const [j,[index,width,offset,pair,prefix]] of plans('m4e',256).entries()){
    const b=pair[0],u=counts[b]++;
    const coin=bits((j*j+5*j+11)^(j*3571+901))%2;
    labels.push(coin);
    for(const [k,tag] of [...prefix,pair[coin]].entries()){
      const row={width,index,slot:offset+k,tag};
      for(const [clk,t] of ticks.entries()){
        let v=30500000-30000*clk;
        if(kind==='constant_gap'&&tag==='m4e')v-=650000;
        if(kind==='history4')v+=F.has(hist)?700000:-700000;
        if(k===8){
          const sg=coin?-1:1;
          if(kind==='visible')v+=50000*sg;
          if(kind==='lagged')v+=labels[j-1]?-50000:50000;
          if(['under','edge','last_clock','second_control'].includes(kind)){
            const short=kind==='under'||kind==='last_clock'&&clk===2||kind==='second_control'&&b==='c8x64';
            v+=sg*(u<(short?94:95)?5000:-5000);
          }
        }
        row[t]=v;
      }
      hist=(8*hist+tags.indexOf(tag))&4095;
      rows.push(row);
    }
  }
  return [rows,labels];
}
function main(){
  ok.deepEqual(get('design92.json'),proof());
  const examples={},small=[];
  for(const k of ['equal','constant_gap','under','edge','last_clock','second_control','history4','visible','lagged']){
    const v=evaluate('m4e',256,...fixture(k));
    ok.equal(v.passes,['constant_gap','edge','visible'].includes(k));
    examples[k]=v;
  }
  const predict={
    last:h=>h&1,prefix:(h,j)=>bits(h*11+j)%2,tie:h=>h%4?bits(h)%2:-1,anticipation:(h,j,b)=>b
  };
  for(const [model,f] of Object.entries(predict)){
    const counts=Array(13).fill(0);
    function walk(path,step,hits){
      if(step===12){counts[hits]++;return}
      for(const y of [0,1])walk(path*2+y,step+1,hits+Number(y===f(path,step,y)));
    }
    walk(0,0,0);small.push({model,counts});
  }
  let dynamic=0;
  for(let n=1;n<=144;n++)for(let k=1;k<=n;k++){
    const a=tail(n-1,k-1),b=tail(n-1,k),bound=tail(n,k);
    ok.equal(a+b,bound);ok(2n*b<=bound);dynamic++;
  }
  ok.deepEqual(get('examples92.json'),{device:false,deterministic_fixture:true,fixed_history:R91,dynamic,examples,small});
  const [a,y]=fixture('edge');
  let faults=0;
  for(const j of [0,1,143,144,286,287]){
    y[j]^=1;ok.throws(()=>evaluate('m4e',256,a,y));y[j]^=1;faults++;
    const row=a[j*9+8];
    for(const k of ['tag','width','slot','index',...ticks]){
      const z=row[k];row[k]=false;ok.throws(()=>evaluate('m4e',256,a,y));row[k]=z;faults++;
    }
  }
  ok.throws(()=>evaluate('m4e',256,a.slice(1),y));faults++;
  console.log('Probe threshold',95,'paths',4*4096,'recurrences',dynamic,'faults',faults);
}
module.exports={evaluate,proof,plans,fixture,tail};
if(require.main===module)main();
