'use strict';
// Independently expand the read sets in the certificate. Partial rows are
// tested by direct bit union at every new segment end.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),crypto=require('node:crypto');
const raw=zlib.gunzipSync(fs.readFileSync(path.join(__dirname,'slot_words.txt.gz')));
a.equal(crypto.createHash('sha256').update(raw).digest('hex'),'a4870478daf25199fd520da8fd896a663d782de178a11f54141181b0c750f68d');
const book='ABCDEFGHIJKLMNOPQRSTUVWXYZabcd',lines=raw.toString('ascii').trimEnd().split('\n');
a.equal(lines.length,3231);a.deepEqual(lines,[...new Set(lines)].sort());
for(const name of process.argv.slice(2)){
 const b=fs.readFileSync(name,'ascii').replaceAll('\r\n','\n');
 a.equal(crypto.createHash('sha256').update(b).digest('hex'),crypto.createHash('sha256').update(raw).digest('hex'))
}
const full=1073741823;
function visible(t,slot){
 for(let k of slot?[6,10,14,18,22,26,29,30]:[6,12,16,20,24,27,30]){
   let n=0;for(let v=t;v;v&=v-1)n++;
   if(n<k)return false;
   t|=((t<<1)&full)|(t>>>29)
 }
 return t===full
}
const d=[6,8,15,22,24],outside=[0,0,0,0,0,0,0],jumps={};
for(let line of lines){
 const p=[...line].map(c=>book.indexOf(c));
 a.equal(p.length,60);a(p.every(x=>x>=0)&&p[0]===0&&p[1]>0&&p[1]<=15);
 const marks=[0,0],passes=[0,0],last=Array(30).fill(-1);
 let gap=0,extra=0;
 for(let i=0;i<120;i++){
    const u=i%60,x=p[u];
    if(last[x]>=0)gap=Math.max(gap,i-last[x]);
    last[x]=i;
    if(i>=60)continue;
    if(!d.includes((p[(u+1)%60]+30-x)%30))extra++;
    marks[i&1]|=1<<x;passes[Math.floor(i/30)]|=1<<x;
    for(let step of [1,2]){
      let bits=0;
      for(let j=i;j<i+6*step;j+=step)bits|=1<<p[j%60];
      a(visible(bits,step===1))
    }
 }
 a.deepEqual(marks,[full,full]);a.deepEqual(passes,marks);a(extra<7);
 outside[extra]++;jumps[gap]=(jumps[gap]??0)+1
}
a.deepEqual(outside,[2,51,437,1373,1193,170,5]);a.deepEqual(jumps,{31:2,33:1844,35:1133,37:252});
const counts=Array(7).fill(0);
function move(group,free,k){
   counts[k]++;
   for(let u=free;u;u&=u-1){
      const b=u&-u;if(k===0&&b!==1)return;
      for(let inc of d){
          const after=(group^b)|(1<<((31-Math.clz32(b)+inc)%30));
          if(visible(after,false))move(after,free^b,k+1)
      }
   }
}
function choose(k,t,from){
   if(k===6){if(visible(t,false))move(t,t,0);return}
   for(let j=from;j<=30-(6-k);j++)choose(k+1,t|(1<<j),j+1)
}
choose(1,1,1);
a.deepEqual(counts,[3431,1030,702,258,56,8,0]);
console.log('Verified paired column constraint',outside,counts);
