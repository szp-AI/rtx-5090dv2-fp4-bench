'use strict';
const ok=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),z=require('node:zlib');
const H=__dirname,R=fs.existsSync(path.resolve(H,'../r61'))?path.resolve(H,'..'):path.resolve(H,'../release');
const read=(...s)=>fs.readFileSync(path.join(...s));
const hash=v=>crypto.createHash('sha256').update(v).digest('hex');
const locked=(p,h)=>{const b=read(p);ok.equal(hash(b),h);return b};
const pins={'protocol67.json':'536edbedf1604ecf9dc77e3d18e99a993f86a5995ec4db12b17f35f11f537f5c',
 'inputs67.json':'ebb2e7b14008c2b7a23d1a19df32e1c06f2a9533755cc495a11340c0acded332',
 'images67.json':'800c1dbffb9048901ff54ead647ae565d8339314c0b8662300c8715376d2328f'};
const load=n=>JSON.parse(locked(path.join(H,n),pins[n]));
const a=load('protocol67.json'),b=load('inputs67.json'),c=load('images67.json');
const labels=['q0','single','grid','loop'],clocks=['wall_ns','event_ns','with_checks_ns'];
const ref={q0:['q0',4,510,1],single:['unified',4,510,1],grid:['unified',1,2040,1],loop:['repeat',1,510,4]};
const units=4n*70093866270720n,words=4*510*128*64;
function mapping(){
 for(const [tag,[image,num,grid,steps]] of Object.entries(ref)){
   const order=[];
   for(let pass=0;pass<num;pass++)for(let slot=0;slot<grid;slot++)for(let s=0;s<steps;s++)
      order.push(510*(pass+s)+slot);
   ok.equal(order.length,2040);ok.equal(Math.min(...order),0);ok.equal(Math.max(...order),2039);
   ok.equal(new Set(order).size,2040);
   ok.deepEqual(a.grid.images[tag],[image,num,grid,steps,hash(JSON.stringify(order))]);
 }
 const owners=[];
 for(let t=0;t<128;t++)for(let z=0;z<64;z++){
   const row=64*(t>>6)+16*(z>>4)+8*((z>>1)&1)+((t&31)>>2);
   const col=32*((t>>5)&1)+8*((z>>2)&3)+2*(t&3)+(z&1);
   ok(row<128&&col<64);owners.push(64*row+col);
 }
 ok.equal(owners.length,8192);ok.equal(new Set(owners).size,8192);ok.equal(a.grid.within_tile,hash(JSON.stringify(owners)));
 ok.equal(a.full_ops,Number(units));ok.equal(a.batch_words,words);
 ok.equal(a.continuous,false);ok.equal(b.device_run,false);ok.equal(c.device_run,false);
 ok.equal(b.original.length,4);ok.equal(b.words,32*4177920);
 const seen=new Set();
 for(let col=0;col<4;col++)for(let j=0;j<8;j++){
   const raw=crypto.createHash('sha256').update('dv2/67/ref/'+col+'/'+j).digest();
   const seed=String(raw.readBigUInt64LE()|(1n<<63n));
   ok.equal(seed,a.trials[col][j]);ok.equal(seed,b.original[col].seeds[j]);
   const sample=b.original[col].samples[j];ok.equal(sample.errors,0);ok.equal(sample.rounds,j?32768:1);
   ok.equal(sample.words,4177920);seen.add(sample.output_sha256);
 }
 ok.equal(seen.size,32);
 const rows=labels.map((t,p)=>['layout',0,-1,p,t]).concat(labels.map((t,p)=>['warm',1,-1,p,t]));
 const front=[];
 for(const [j,str] of ['0123','0132','0213','0231','0312','0321'].entries())
   for(let k=0;k<4;k++)for(let s=0;s<4;s++)front.push([j+2,labels[Number(str[(k+s)%4])]]);
 for(let side=0;side<2;side++){
    const sequence=side?front.slice().reverse():front;
    for(const [p,[i,t]] of sequence.entries())rows.push(['measure',i,side,p,t]);
 }
 ok.deepEqual(rows,a.schedule);
}
function lineage(tag){
 const arm=c.images[tag],{flow,trace}=c.backedges[tag],regs=Array.from({length:arm.reg},(_,j)=>'r'+j);
 ok.equal(arm.nt,128);ok.equal(arm.source,a.sources[tag]);ok.equal(trace.registers,arm.reg);
 let renamed=0;
 const history=new Map(),accs=new Set(),seen=new Set(),metadata=new Set(),scales=new Set(),positions=new Map();
 const deltas=[];
 for(let pass=0;pass<3;pass++){
    for(const entry of trace.steps){
       if(entry.length===2){regs[entry[1]]='index';continue}
       if(entry.length===3){regs[entry[1]]=regs[entry[2]];continue}
       const [idx,d,x,y,q,m,h]=entry;ok.equal(entry.length,7);accs.add(d);
       const id=x+'|'+y,prior=history.get(id);
       for(const k of [d,x,y,q])ok(k%4===0&&k+3<arm.reg);
       for(let r=0;r<4;r++){
          ok.equal(regs[x+r],'r'+(x+r));ok.equal(regs[y+r],'r'+(y+r));
          if(prior)ok.equal(regs[q+r],id+':'+prior+':'+r);
          else ok.equal(regs[q+r],'r'+(q+r));
       }
       const meta=regs[m],scale=regs[m+1];
       ok.equal(scale,regs[h]);ok(/^r\d+$/.test(meta)&&/^r\d+$/.test(scale));
       scales.add(scale);metadata.add(meta);seen.add(id);
       if(!pass&&d!==q)renamed++;
       const gen=(prior||0)+1;
       history.set(id,gen);
       for(let r=0;r<4;r++)regs[d+r]=id+':'+gen+':'+r;
       if(pass===2)deltas.push(pass*264+idx-positions.get(id));
       positions.set(id,pass*264+idx);
    }
 }
 ok.equal(metadata.size,4);ok.equal(scales.size,1);ok.equal(seen.size,16);
 for(const n of history.values())ok.equal(n,48);
 ok.deepEqual(flow,{chains:16,slots:264,matrix:256,destinations:accs.size,updates:16,renames:renamed,
             gap_positions:[Math.min(...deltas),Math.max(...deltas)]});
}
const meterFile=path.join(R,'r64','power_interval.cjs');
locked(meterFile,'f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
const {compare}=require(meterFile);
const base=path.join(R,'r61');
const dep=locked(path.join(base,'SHA256SUMS'),'1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542');
for(const line of dep.toString('ascii').trimEnd().split('\n')){
   const [h,f]=line.split('  ');ok.equal(path.basename(f),f);locked(path.join(base,f),h);
}
const {auditMeter}=require(path.join(base,'independent.cjs'));
function near(x,y){ok(Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<=1e-12*Math.max(1,Math.abs(x)))}
function check(d,out){
 ok.equal(d.complete,true);ok.deepEqual(d.references,pins);
 const codes={};
 for(const name of ['design67.py','form67.py','flow67.py','trial67.py','check67.py'])codes[name]=hash(read(H,name));
 ok.deepEqual(d.program,codes);
 ok.deepEqual(d.uploads,b.packed.map(x=>x.slice(0,2)));ok.deepEqual(d.final_inputs,d.uploads);
 ok.deepEqual(Object.keys(d.device_capacity).sort(),['q0','repeat','unified']);
 for(const [k,n] of Object.entries(d.device_capacity))ok(Number.isInteger(n)&&n>=3&&n*c.images[k].reg<=512);
 ok.equal(d.rows.length,200);let end=0,calls=0;
 for(const [i,x] of d.rows.entries()){
   ok.deepEqual([x.phase,x.index,x.side,x.pos,x.tag],a.schedule[i]);
   ok.deepEqual([x.launches,x.grid,x.trips],ref[x.tag].slice(1));
   ok.deepEqual([x.count,x.words,x.errors,x.boundaries],[4,words,0,true]);
   ok(x.include_start>end&&x.begin_ns>x.include_start&&x.end_ns>x.begin_ns&&x.checked_ns>x.end_ns);
   end=x.checked_ns;calls+=x.launches;
   ok.equal(x.wall_ns,x.end_ns-x.begin_ns);ok.equal(x.with_checks_ns,end-x.include_start);
   ok(end<1e11&&x.wall_ns<14e8&&x.event_ns<12e8&&x.event_ns*999<=x.wall_ns*1000+2e6);
 }
 ok.equal(calls,500);
 const trace=d.samples.flatMap((q,j)=>(q.retry_bad?[0,1,1,0]:[0,1]).map(n=>[j,n]));
 ok.deepEqual(d.client_checks,trace);ok.equal(out.paired_censuses,trace.length/2);
 const {monitor,active}=auditMeter(d,['measure']);
 for(const [k,v] of Object.entries(monitor))ok.equal(out.samples[k],v);
 ok.deepEqual(out.samples.active,active);
 for(const t of d.rechecks)ok(t[3].W>0&&t[4].W>0);
 const sub=d.rows.slice(8),first=sub[0].include_start;
 const power=compare(d.samples,first,end);
 ok.deepEqual(out.power,power);
 ok.equal(out.timing_eligible,power.consistent===true&&power.enough_coverage);
 ok.equal(out.duration_verdict,null);
 ok.equal(out.words,d.rows.length*words);ok.equal(out.launches,calls);ok.equal(out.timed_launches,480);
 ok.equal(out.timed_batches,192);ok.equal(out.batches,200);
 near(out.whole_segment_TOPS,Number(units*192n)/(1000*(end-first)));
 let candidates=[];
 for(const tag of labels){
    let valid=tag==='grid'||tag==='loop';
    for(const clock of clocks)for(const ix of [0,1,2]){
       const group=ix===0?sub:sub.filter(q=>q.side===ix-1);
       function times(label){
          const r=Array(6).fill(0);
          for(const row of group)if(row.tag===label)r[row.index-2]+=row[clock];
          return r;
       }
       const sum=arr=>arr.reduce((x,y)=>x+y,0),series=times(tag),n=sum(series);
       const amount=units*BigInt(group.length/4),rec=out.scores[tag][clock][ix];
       ok.equal(n,rec.ns);near(rec.TOPS,Number(amount)/(n*1000));
       for(const key of ['q0','single']){
         const base=times(key),all=sum(base),y=rec.versus[key];
         const ratios=base.map((v,i)=>v/series[i]);
         const allBut=base.map((v,i)=>(all-v)/(n-series[i]));
         near(y.ratio,all/n);ok.equal(y.wins,ratios.filter(x=>x>1).length);
         ok.deepEqual(y.input_ratio,ratios);
         ratios.sort((u,v)=>u-v);near(y.median,(ratios[2]+ratios[3])/2);
         ok.deepEqual(y.leave_one_out,[Math.min(...allBut),Math.max(...allBut)]);
         const great=amount*10000n>23117824n*1000n*BigInt(n)||BigInt(all)*100000n>102244n*BigInt(n);
         const pass=(all>n&&great&&y.wins>=5&&Math.min(...allBut)>1);
         ok.equal(pass,y.nominated);
         if(clock!=='with_checks_ns'&&(key==='q0'||tag==='grid'))valid&&=pass;
       }
    }
    if(valid)candidates.push(tag);
 }
 ok.deepEqual(out.nominated,candidates);
 return {calls,words:out.words,nominated:candidates};
}
mapping();for(const k of ['q0','unified','repeat'])lineage(k);
if(process.argv[2]==='--pipe'){
 const {synthetic,trial,analysis}=JSON.parse(fs.readFileSync(0,'utf8'));ok.equal(synthetic,true);
 console.log('Synthetic',check(trial,analysis));
}else if(process.argv.length===4){
 const raw=read(process.argv[2]),s=JSON.parse(read(process.argv[3]));ok.equal(hash(raw),s.capture);
 console.log(JSON.stringify(check(JSON.parse(z.gunzipSync(raw)),s)));
}else{
 ok.equal(process.argv.length,2);console.log('Static checks only. 32 inputs, 2040 tiles, three instrumented traces, 200 batches.');
}
