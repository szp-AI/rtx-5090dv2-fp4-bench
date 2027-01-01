'use strict';
// Direct set union over segment intervals. Neither the ring-gap formula nor the search is used.
const fs=require('node:fs'),path=require('node:path'),h=require('node:crypto'),a=require('node:assert/strict');
const top=fs.existsSync(path.join(__dirname,'tap_phase.py'))?__dirname:path.join(__dirname,'..','public');
const grab=k=>fs.readFileSync(path.join(__dirname,k)),digest=b=>h.createHash('sha256').update(b).digest('hex');
const z=JSON.parse(grab('burst_summary.json'));
const prior=JSON.parse(fs.readFileSync(path.join(top,'tap_phase.json'))).policies;
const model={1:[0,25,20,3,28,23,15,10,5,18,13,8],3:[0,8,3,14,29,7,16,25,20,28,13,22],6:[0,3,6,9,12,15,13,16,19,22,25,28]};
const rev='7b0eac96a4db594a17c4df1b8a803dd702d32127';
a.equal(z.original_revision,rev);a.equal(z.source,digest(grab('burst_phase.py')));
a.equal(z.prior,digest(fs.readFileSync(path.join(top,'tap_phase.py'))));
a.equal(z.rotation_source,'b2f714cfcd20c3acb5e82f1e0183fdda321e2ed6726f5ad1641b79e288571126');
if(process.argv[2]){
 a.equal(z.rotation_source,digest(fs.readFileSync(path.join(process.argv[2],'r119','rotate119.py'))));
 a.equal('2eaf89112491a7389f1230e59cc2bc85458e2b1f40ccf0399d1baa9c6ee076b6',digest(fs.readFileSync(path.join(process.argv[2],'r112','README.md'))));
}
a.equal(z.device,false);a.equal(z.work,0);
function rebuild(k){
 if(k==='six')return Array.from({length:30},(_,j)=>7*j%30);
 let order=z.order[k],q=order.length,t=Array(30).fill(-1);
 a.deepEqual([...order].sort((a,b)=>a-b),Array.from({length:q},(_,i)=>i));
 for(let r=0;r<30;r++){
    let group=7*r%30,block=group-group%q;
    t[block+order[group%q]]=r
 }
 a.deepEqual(new Set(t).size,30);
 return t
}
function make(mode,k,m,n){
 const lookup=rebuild(k);a.deepEqual(lookup,z.lookup[k]);
 const off=mode==='prior'?prior[k]:mode==='R119'?model[m]:z.offsets[k];
 return Array.from({length:n},(_,i)=>{
   if(mode==='initial')return i%30;
   if(mode==='block30')return (i+Math.floor(i/30)*({1:7,3:1,6:0}[m]))%30;
   let v=(off[i%12]+Math.floor(i/12))%30;
   return mode==='corrected'?lookup[v]:mode==='prior'&&m===6?(7*v)%30:v
 })
}
function strips(r,m,j=0){
 let x=0;
 for(let k=0;k<m;k++)x|=1<<((j+r*7+k*30/m)%30);
 return x
}
function times(t,m,step){
 let last=Array.from({length:step},()=>Array(30).fill(-1));
 let first=0,max=0;
 for(let i=0;i<t.length*2;i++){
   let s=strips(t[i%t.length],m),h=last[i%step];
   for(let j=0;j<30;j++)if((1<<j)&s){
      if(h[j]<0)first=i+1;
      else max=Math.max(max,(i-h[j])/step);
      h[j]=i
   }
 }
 let blind=last.flat().filter(n=>n<0).length*30;
 return [blind,blind?null:first,blind?null:max]
}
function pop(x){
 let n=0;
 while(x){x&=x-1;n++}
 return n
}
function visible(t,m,i){
 let hits=new Uint32Array(30);
 for(let j=0;j<30;j++)for(let w=i;w<i+6;w++)hits[j]|=strips(t[w%t.length],m,j);
 let result=[];
 for(let j=0;j<30;j++){
   let current=0;
   for(let k=j;k<30;k++){
     current|=hits[k];
     let x=pop(current);
     if(j===0)result.push(x);else a.equal(x,result[k-j])
   }
 }
 return result
}
const done=new Set();
for(const r of z.rows){
 let {key:k,m,model:mode,period:n}=r;
 a.equal(n,mode==='block30'?900:360);
 a.equal(m,{first180:1,tight31:1,three:3,six:6}[k]);
 a((k==='tight31'?['prior','corrected']:['initial','block30','R119','prior','corrected']).includes(mode));done.add(k+'/'+mode);
 const seq=make(mode,k,m,n),out=[],counts=[],ref=visible([0,1,2,3,4,5],m,0);
 a.equal(digest(Buffer.from(seq)),r.rotation);
 let min=Array(30).fill(30),max=Array(30).fill(0),loss=Array(30).fill(0);
 const frequencies=new Map();
 for(let i=0;i<n;i++){
   const y=visible(seq,m,i);
   out.push(y);
   let total=0;
   for(let d=0;d<30;d++){
     min[d]=Math.min(min[d],y[d]);max[d]=Math.max(max[d],y[d]);
     if(y[d]<ref[d])loss[d]++;
     total+=(30-d)*y[d]
   }
   counts.push(total);
   frequencies.set(total,1+(frequencies.get(total)||0))
 }
 a.deepEqual([min,max,loss],[r.min_at_length,r.max_at_length,r.loss_at_length]);
 a.equal(digest(JSON.stringify(out)),r.coverage);
 a.deepEqual([Math.min(...counts),Math.max(...counts),counts.indexOf(Math.min(...counts))],[r.low,r.high,r.first_low]);
 a.equal(r.below,counts.filter(v=>v<({1:11815,3:13503,6:13950}[m])).length);
 a.equal(counts.reduce((x,y)=>x+y),r.total);
 a.deepEqual([...frequencies].sort((x,y)=>x[0]-y[0]),r.hist);
 const spaces=[m,1].flatMap(v=>[1,6,12].map(j=>times(seq,v,j)));
 a.deepEqual(spaces,r.spacing);
 if(mode==='corrected'){
    a.equal(r.below,0);a(loss.every(x=>x===0));a(spaces.every(x=>x[0]===0&&x[1]<=360));
    a.deepEqual(spaces.map(t=>t[2]),z.rows.find(q=>q.key===k&&q.model==='prior').spacing.map(t=>t[2]))
 }
}
a.equal(done.size,17);a.equal(z.rows.length,17);
console.log('Checked every start and every interval',z.rows.filter(r=>r.model==='corrected').map(r=>r.low));

const d=JSON.parse(grab('burst_host.json'));
a.equal(d.code,digest(grab('burst_replay.py')));a.equal(d.phase,digest(grab('burst_phase.py')));
a.equal(d.phase,z.source);a.equal(d.consumer,'e7588ada689c0153e5a6f6eb77fccb8f89c17f8757cca18fa674d4e77c42629a');
a.equal(d.mode,'CPU-only');a.equal(d.device,false);a.equal(d.credited_operations,0);a.equal(d.negative_states,136);
a.equal(d.source_row_count,256);a.equal(d.reference_count,64);
a.deepEqual(d.policies.map(x=>x.name),['first180','tight31','three','six']);
const total=[0,0,0,0],PAD=16384,U=557056,B=16711680;
for(const s of d.policies){
  const x=z.rows.find(r=>r.key===s.name&&r.model==='corrected'),m=x.m,found=new Set(),keys=new Set(),trial=[];
  a.equal(s.m,m);a.equal(s.jobs,360);
  let count=0,amount=0,words=0;const corrected=make('corrected',s.name,m,360);
  for(let i=0;i<360;i++){
    const r=corrected[i],slot=i%6;
    const token=i%12<6?150:105;
    keys.add(slot*30+r);found.add((slot+6*(token===105))*30+r);
    if(!trial[i%12]&&r%6!==slot)trial[i%12]=[slot,token,r,(7*r)%30];
    let end=PAD;
    for(let step=0;step<30;step++){
      end+=2*PAD;count+=2;amount+=2*PAD;
      const groups=new Set();
      for(let k=0;k<m;k++){
        const g=(step+7*r+30*k/m)%30;groups.add(g);
        const from=PAD+U*g,to=PAD+step*(m*U+2*PAD)+2*PAD+k*U;
        a.equal(to,end);a(from>=PAD&&from+U<=PAD+B);
        end+=U;words+=U/4;amount+=U;count++;
      }
      a.equal(groups.size,m);
    }
    a.equal(end-PAD,x.byte_count);
  }
  a.equal(keys.size,180);a.equal(found.size,360);
  a.equal(s.address_plans,keys.size);a.equal(s.slot_rotations,keys.size);a.equal(s.joint,found.size);
  a.deepEqual(s.first_copy_witnesses,trial);
  for(const [slot,token,r,g]of trial){
    for(let j=slot+(token===105?6:0);j<60;j+=12)a.notEqual((7*j)%30,g);
  }
  a.equal(s.checked_words,words);a.equal(s.checked_bytes,amount);a.equal(s.copies,count);
  a.equal(s.omitted_words_rejected,24);
  for(let i=0;i<4;i++)total[i]+=[amount,words,count,s.omitted_words_rejected][i];
}

a.deepEqual(total,[67593830400,16544563200,205200,96]);console.log('CPU replay reference',total)
