'use strict';
// Rebuild one-second integrals and all bracketing readings by a forward scan.
// Private input files are optional and are never modified.
const fs=require('node:fs'),path=require('node:path'),gzip=require('node:zlib'),assert=require('node:assert/strict');
const sha=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const NS=1000000000;
function replay(d){
 const a=d.samples;
 assert.equal(d.complete,true);
 assert(a.length>=15&&a.every(r=>r.limit===400&&r.enforced===400&&r.C<63&&!(r.flags&232)));
 let gap=0;
 for(const [i,v] of a.entries()){
    assert(v.start_ns<=v.e0_ns&&v.e0_ns<=v.e1_ns&&v.e1_ns<v.sample_ns);
    if(i){
       assert(a[i-1].sample_ns<v.start_ns&&v.delta_mJ>=a[i-1].delta_mJ);
       if(i>12&&i<=a.length-2)gap=Math.max(gap,v.sample_ns-a[i-1].start_ns)
    }
 }
 const begin=a[12].sample_ns,n=Math.floor((a.at(-2).start_ns-begin)/NS);
 assert(n>=10&&n<=2200);
 let lo=0,hi=0,p=0;
 const energy=[],seconds=[];
 for(let k=0;k<=n;k++){
    const t=begin+k*NS;
    while(lo+1<a.length&&a[lo+1].e1_ns<=t)lo++;
    while(hi<a.length&&a[hi].e0_ns<t)hi++;
    assert(a[lo].e1_ns<=t&&hi<a.length&&lo<=hi&&a[hi].e1_ns-a[lo].e0_ns<2*NS);
    energy.push([a[lo].delta_mJ,a[hi].delta_mJ]);
    if(k===n)break;
    let x=Infinity,y=-1,z=-1,count=0,dist=Infinity;
    for(;p<a.length&&a[p].e1_ns<t+NS;p++){
      const q=a[p];
      if(q.e1_ns<t||q.sample_ns>t+NS)continue;
      const offset=Math.abs(2*t+NS-q.e1_ns-q.sample_ns);
      const mw=Math.round(1000*q.W);
      assert(mw>=0&&Math.abs(mw-1000*q.W)<1e-4);
      x=Math.min(x,mw);z=Math.max(z,mw);count++;
      if(offset<dist){y=mw;dist=offset}
    }
    assert(count>0);seconds.push([x,y,z,count])
 }
 const expose=b=>{
    const v=seconds.slice(b).reduce((q,y)=>q.map((x,j)=>x+y[j]),[0,0,0,0]);
    return {seconds:n-b,energy:[energy[n][0]-energy[b][1],energy[n][1]-energy[b][0]],
       integral:v.slice(0,3),count:v[3]}
 };
 let total=0,lower=0,upper=0;
 for(let j=62;j<=n;j++){
    total++;
    lower+=Number(energy[j][0]>energy[j-60][1]+24000000);
    upper+=Number(energy[j][1]>energy[j-60][0]+24000000)
 }
 return {full:expose(0),settled:expose(2),samples:a.length,limit_W:400,peak_C:Math.max(...a.map(x=>x.C)),
   max_gap_ns:gap,complete_60s:total,above_400_lower:lower,above_400_upper:upper};
}
function classify(v){
 const [e,f]=v.energy,[a,c,b]=v.integral;
 assert([a,b,c,e,f,v.count,v.seconds].every(x=>Number.isSafeInteger(x)&&x>0));
 assert(a<=c&&c<=b&&e<=f&&v.count>=v.seconds);
 return [20*c>=19*f&&20*c<=21*e,20*a>=19*f&&20*b<=21*e,400000*v.seconds<e,400000*v.seconds>=f];
}
function readCases(dir){
 const files={K780:'k_trial/k780-record',order:'korder_trial/samples',rows:'extra_trial/samples',
    transfer:'transfer_trial/run','fp.screen':'fp_trial/screen','fp.r61':'fp_trial/r61',
    'fp.eight':'fp_trial/eight','fp.scale':'fp_trial/scale','twelve.screen':'twelve_trial/screen',
    'twelve.placebo':'twelve_trial/placebo','twelve.twelve':'twelve_trial/twelve','twelve.original':'twelve_trial/original'};
 const cases={};
 for(const [key,name] of Object.entries(files)){
    const p=path.join(dir,name+'.json.gz');
    if(!fs.existsSync(p))continue;
    const data=gzip.gunzipSync(fs.readFileSync(p));
    cases[key]={artifact:sha(data),...replay(JSON.parse(data))}
 }
 assert(Object.keys(cases).length>0);
 return {format:'fixed-meter-range-1',power_cap_W:400,cases}
}
const file=path.join(__dirname,'board_windows.json');
if(require.main===module&&process.argv[2]==='--fixtures'){
 const tests=JSON.parse(fs.readFileSync(0));
 for(const [d,want,answers] of tests){
    const actual=replay(d);
    assert.deepEqual(actual,want);
    assert.deepEqual([classify(actual.full),classify(actual.settled)],answers);
 }
 console.log('Energy interval tests',tests.length)
}else if(require.main===module){
 const doc=JSON.parse(fs.readFileSync(file));
 if(process.argv[2])assert.deepEqual(readCases(process.argv[2]),doc);
 assert.equal(doc.format,'fixed-meter-range-1');assert.equal(doc.power_cap_W,400);
 for(const [k,v] of Object.entries(doc.cases)){
    assert.equal(v.settled.seconds+2,v.full.seconds);assert.equal(v.limit_W,400);assert(v.peak_C<63);
    assert.equal(v.complete_60s,Math.max(0,v.settled.seconds-59));
    assert(v.above_400_lower>=0&&v.above_400_lower<=v.above_400_upper&&v.above_400_upper<=v.complete_60s);
    console.log(k,v.settled.seconds,classify(v.settled));
 }
}
module.exports={replay,classify,readCases};

