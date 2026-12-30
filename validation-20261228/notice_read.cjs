'use strict';
// Optional second classification against local logs. Emits no lines, names or account fields.
const a=require('node:assert/strict'),P=require('node:path'),fs=require('node:fs'),zip=require('node:zlib');
function classify(line){
 if(line.startsWith('WARN ')){
    if(!line.startsWith('WARN pool session ended with ')||!line.includes(' submit(s) unresolved: ')){
        a(!/unresolved|awaiting ACK/i.test(line));return ['warning',0,0]
    }
    const counts=Array.from(line.matchAll(/\b\d+\b/g),m=>Number(m[0]));
    a.equal(counts.length,3);const [n,x,y]=counts;
    const expected='WARN pool session ended with '+n+' submit(s) unresolved: '+x+' awaiting ACK, '+y+' awaiting writer notice; outcomes may be unknown, no replay';
    a(line===expected&&n===x+y&&n>0&&counts.every(Number.isSafeInteger),'pending categories');
    return ['unknown',x,y]
 }
 if(!line.startsWith('ERROR '))return null;
 const auth=/authorize failed/i.test(line);
 if(/closed/i.test(line)&&/connection/i.test(line))return [auth?'auth_closed':'closed',0,0];
 return [(auth&&/timed out waiting for response/i.test(line))?'auth_timeout':'other',0,0]
}
function collect(d,raw,dir){
 const parts=raw.parts,found=new Set();
 for(const file of fs.readdirSync(dir,{withFileTypes:true})){
    if(!file.isFile()||file.isSymbolicLink()||!file.name.toLowerCase().includes('pearlhash'))continue;
    const rows=fs.readFileSync(P.join(dir,file.name),'utf8').replace(/^\uFEFF/,'').split(/\r?\n/);
    rows.pop();
    let i=null,entries=[];
    for(const r of rows){
       if(!/^20\d\d-\d\d-\d\d \d\d:\d\d:\d\d/.test(r))continue;
       const t=Date.parse(r.slice(0,19).replace(' ','T')+'Z')/1000-d.epoch;
       a(Number.isInteger(t));
       if(i===null){
          i=parts.findIndex(v=>v.first===t);
          if(i<0)break;
          a(!found.has(i));found.add(i)
       }
       if(t>parts[i].last)break;
       const kind=classify(r.slice(19).trim());
       if(kind)entries.push([t,...kind])
    }
    if(i!==null&&i>=0)a.deepEqual(entries,d.parts[i])
 }
 a.equal(found.size,parts.length);
}
if(require.main===module){
 const [snapshot,side,logs]=process.argv.slice(2);
 const d=JSON.parse(fs.readFileSync(side));
 const raw=JSON.parse(zip.gunzipSync(fs.readFileSync(P.join(snapshot,'mining.json.gz'))));
 collect(d,raw,logs);console.log('Source warning and error categories agreed. No account data copied.')
}
module.exports={classify,collect};
