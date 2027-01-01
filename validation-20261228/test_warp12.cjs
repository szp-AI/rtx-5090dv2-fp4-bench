'use strict'
const a=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto')
const {owner,verify}=require('./warp12_geometry.cjs')
const table=fs.readFileSync(0,'utf8').trim().split(/\r?\n/)
const q=verify()
a.equal(table.length,2)
for(const [i,mode]of ['sum','peak'].entries()){
 const m=Buffer.alloc(q.words*4)
 for(let v=0;v<q.words;v++){
   const p=v>>13,row=(v>>6)%128,col=v%64
   const [w,j]=owner(mode,p,row>>4,col>>3)
   const lane=4*(row%8)+(col%8>>1)
   const reg=(row>>3&1)*2+(v&1)
   m.writeUInt32LE(((w*12+j)*32+lane)*4+reg,4*v)
 }
 a.equal(table[i],mode+' '+crypto.createHash('sha256').update(m).digest('hex'))
}
console.log('Verified both inverse output permutations',2*q.words,'CPU only')
