'use strict';
// Synthetic counters and clocks used by negative tests only. No device results.
const {plan,pin}=require('./independent71.cjs'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const tags=['q0','c8x64','p16t0321u32','xv32O3'],code={};
for(const n of ['plan71.py','run71.py','study71.py'])
 code[n]=crypto.createHash('sha256').update(fs.readFileSync(path.join(__dirname,n))).digest('hex');
const control={E:1,EAT:2,EATRW:3,EATRB:4,EATRI:5};
const d={plan:pin,code,host_sizes:control,device_sizes:control,rows:[],groups:[],checkpoints:[],samples:[],
   seen:true,complete:true,device_capacity:{q0:3,c8x64:6,p16t0321u32:1,xv32O3:1},rechecks:[],client_checks:[],
   after_release:true,final_check:true,availability_bytes:1024,end_ns:0};
function sample(t,force=false){
 if(!force && t-d.samples.at(-1).start_ns<205000000){d.checkpoints.push([t,-1]);return}
 const id=d.samples.length,active=id>=12;
 d.checkpoints.push([t,id]);
 d.client_checks.push([id,0],[id,1]);
 d.samples.push({C:45,util:active?99:3,clock:2400,flags:0,limit:400,enforced:400,W:active?365:25,
     external:0,compute:0,new_mixed:0,retry_bad:0,start_ns:t,e0_ns:t+5,e1_ns:t+65,sample_ns:t+80,
     delta_mJ:Math.trunc((t-1e9)*365/1e6)});
}
for(let i=1;i<=13;i++)sample(i*1e9,true);
function add(phase,index,slot,tag){
  const i=d.rows.length,t=13.5e9+i*40e6,w=30e6+100*i;
  sample(t+200);sample(t+10000+w+200);
  const r={phase,index,slot,tag,errors:0,words:4177920,boundaries:true,include_start:t,
     begin_ns:t+10000,end_ns:t+10000+w,checked_ns:t+20000+w,event_ns:w-200,wall_ns:w};
  d.rows.push(r);return r;
}
for(let i=0;i<3;i++)for(const [j,t] of tags.entries())add(i?'warm':'layout',i,j,t);
for(const g of plan.order){
 const plain=g.mode==='off';
 const flank=()=>g.tags.forEach((t,j)=>add('plain',g.index,j,t));
 flank();
 const raw=[],planned=[],event_ns=[];
 for(const [j,t] of g.tags.entries()){
   const r=add(plain?'plain':'profiled',g.index,j,t);
   const name='x'+String(j).padStart(2,'0')+'_'+t+'_'+g.index+'_'+j;
   raw.push({name,counters:[15e9,14e9+j,2139095040,1e9,3e9+j].slice(0,g.mode.length)});planned.push(name);event_ns.push(r.event_ns);
 }
 flank();
 d.groups.push(plain?null:{raw:raw.reverse(),planned,event_ns,passes:1,dropped:0,manual:true,metrics:plan.metrics[g.mode]});
}
sample(83.2e9,true);sample(83.3e9,true);d.end_ns=83.4e9;
if(process.argv[2]!=='--test')throw Error('test input only');
process.stdout.write(JSON.stringify({synthetic:true,fixture:d}));
