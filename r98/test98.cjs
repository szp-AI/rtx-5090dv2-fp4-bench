'use strict';
const {source,recover}=require('./check98.cjs'),fs=require('node:fs'),ok=require('node:assert/strict');
const v=JSON.parse(fs.readFileSync(0,'utf8'));
ok.equal(v.length,107);
for(let n of [65,71,78]){
 const d=source(n),expected=recover(n,d),tests=v.filter(r=>r[0]===n);
 ok.equal(tests.length,n===65?35:36);
 for(const [,path,value] of tests){
    ok(path.length>0&&path.length<=6);
    const key=path.at(-1);
    let h=d;
    for(const k of path.slice(0,-1)){
        ok(Object.hasOwn(h,k));h=h[k];
    }
    ok(Object.hasOwn(h,key));
    const old=h[key];ok.notEqual(old,value);
    try{
       h[key]=value;
       ok.throws(()=>recover(n,d),String(path));
    }finally{h[key]=old}
 }
 ok.deepStrictEqual(recover(n,d),expected);
}
console.log('R98 rejected altered records',v.length);
