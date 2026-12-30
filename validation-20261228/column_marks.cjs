'use strict';
// Derive all reference files without NumPy, and count unordered pairs directly.
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const HERE=__dirname,ROOT=HERE;
const table=JSON.parse(fs.readFileSync(path.join(HERE,'column_marks.json')));
const prior=JSON.parse(fs.readFileSync(path.join(ROOT,'scale_bytes.json')));
function mul(u,v){
 let out=0;
 for(let i=0;i<4;i++)for(let j=0;j<4;j++)if(u>>i&1&&v>>j&1)out^=1<<(i+j);
 for(let i=6;i>=4;i--)if((out>>i)&1)out^=19<<(i-4);
 return out
}
function check(q,folder){
 const w=Array.from({length:16},(_,m)=>(m&1?-1:1)+(m&2?-4:4)+(m&4?-16:16)+(m&8?-64:64));
 const bits=Buffer.alloc(4080*8);
 for(let j=0;j<4080;j++)for(let i=0;i<8;i++)bits[8*j+i]=(j&15)^mul(i,(j>>4)&15)^mul(mul(i,i),j>>8);
 let pairs=0,same=0;
 const hist=[0,0,0],moments=[0,0,0,0];
 for(let i=0;i<4080;i++)for(let j=0;j<i;j++){
    let d=0;
    for(let k=0;k<8;k++)d+=Number(w[bits[8*i+k]]!==w[bits[8*j+k]]);
    a(d>=6&&d<=8);
    if((i>>3)===(j>>3)){a.equal(d,8);same++}
    pairs++;hist[d-6]++;
    moments[0]++;moments[1]+=8-d;moments[2]+=Number(d===6)
 }
 a.equal(pairs,8321160);
 a.deepEqual(q.summary,{fragments:4080,code:sha(bits),weights:w,distances:hist,moments,same_panel:same});
 a.equal(q.version,1);a.equal(q.device_runs,0);a.equal(q.qualified,null);
 a.deepEqual(q.older,prior.sets.map(s=>s.input));
 const files={};
 function test(name,b){
    files[name]=sha(b);
    if(folder)a.equal(sha(fs.readFileSync(path.join(folder,name))),files[name]);
 }
 const bytes=Buffer.alloc(12552120,0x11),codes=[4,8,12,9,13,14];
 const sign=(m,r)=>(r+Math.floor(r/3)+m%7)%2?-1:1;
 for(let p=0;p<510;p++){
    for(let t=0;t<8;t++){
       bytes.writeUInt32LE(0x11111111*codes[(p+t)%6],12533760+36*p+4*t);
       for(let l=0;l<32;l++)for(let q=0;q<4;q++){
          const i=24576*p+512*t+l*16+q*4;
          const r=t*16+(l>>2)+(q%2)*8;
          if(sign(p,r)<0)bytes.writeUInt32LE(0x99999999,i);
          if((bits[p*64+t*8+(l>>2)]>>q)&1)bytes.writeUInt32LE(0x99999999,i+4096);
       }
    }
    bytes.writeUInt32LE(0x7f7e7d7c,12533760+36*p+32);
 }
 test('set2.bin',bytes);
 for(const n of [2,32768,65536]){
   const output=Buffer.alloc(4*4177920);
   for(let p=0;p<510;p++)for(let r=0;r<128;r++){
     const offset=(128*p+r)*256,unit=sign(p,r)*n/16;
     for(let c=0;c<64;c++)output.writeFloatLE(w[bits[64*p+c]]*unit,offset+4*c)
   }
   test('set2-'+n+'.f32',output)
 }
 a.deepEqual(files,q.files);
 return {pairs,same,hist}
}
if(require.main===module)console.log('Direct comparisons and word checks',check(table,process.argv[2]));
module.exports={mul,check,table};
