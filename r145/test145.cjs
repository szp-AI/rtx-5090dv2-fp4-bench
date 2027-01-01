'use strict'
const ok=require('node:assert/strict'),fs=require('node:fs'),z=require('node:zlib')
const c=require('./check145.cjs'),clock=require('./clock145.cjs')
const [scope,protocol,key,count,[rows,packets],list]=JSON.parse(fs.readFileSync(0,'utf8'))
ok.equal(scope,'simulated only');ok.equal(protocol,c.policy())
ok.equal(key,c.old.sha('synthetic-clock-examples-only'))
ok.equal(list.length,5)
let prior=null,m=0
function reject(f){ok.throws(f);m++}
function damage(item,k,v,f){
 const hold=item[k]
 item[k]=v
 try{reject(f)}finally{item[k]=hold}
}
for(const [ix,[s,q,expect]] of list.entries()){
 const raw=Buffer.from(s,'base64')
 ok.equal(raw.toString('base64'),s)
 const o=c.verify(raw,null,q,key,ix>=3?prior:null,true)
 c.old.same(o,expect)
 if(!ix)prior=o
 if(ix>=3){
    ok.equal(o.all_1800s,ix===4);ok.equal(o.duration_pass,ix===4)
    ok.equal(o.windows.at(-1).smallest,ix===4?86093:86077)
    for(const override of [{qualified:false},{source:'00'}]){
       reject(()=>c.verify(raw,null,q,key,{...prior,...override},true))
    }
    continue
 }
 ok.equal(o.qualified,ix===0);ok.equal(o.ready,ix!==2)
 if(ix)continue
 const d=JSON.parse(z.gunzipSync(raw)),s0=d.segment,x=s0.rows,ts=d.packets
 for(const i of [0,4,8,12,1024,2044]){
    const a=x.slice(i,i+4),p=ts[i/4],test=()=>clock.check(a,a[3][3],[p],'a60')
    test()
    for(const row of a)for(let j=8;j<14;j++)damage(row,j,row[j]+1000000,test)
    damage(p,0,p[0]+1000000,test)
    for(const w of p[1])for(let j=0;j<4;j++)damage(w,j,w[j]+1000000,test)
    damage(a[0],5,a[0][1]+1,test)
    damage(p[1],2,p[1][0],test);damage(p,0,true,test);damage(p[1][1],0,-1,test)
    for(const row of a)for(let j=0;j<8;j++)damage(row,j,-1,()=>c.validate(s0,false,'pilot',null))
 }
 c.validate({...s0,rows:rows.concat(x.slice(8))},false,'pilot',null)
 for(const start of [0,4])clock.check(rows.slice(start,start+4),rows[start+3][3],[packets[start/4]],'a60')
 reject(()=>clock.check(rows,rows.at(-1)[3],packets,'a60'))
 reject(()=>clock.check(x,s0.decisions.at(-1),ts.slice(1),'a60'))
 reject(()=>clock.check(x,s0.decisions.at(-1),ts,'q0'))
 reject(()=>clock.check(x,x.at(-1)[4]+1,ts,'a60'))
 const run=()=>c.verify(z.gzipSync(JSON.stringify(d),{level:1}),null,q,key,null,true)
 for(const [k,v] of Object.entries({series:'unrelated',tag:'both',kind:'device',complete:false,negative:25,
      blocks:{a60:1,q0:2},launches:2047,pilot:'extra',identity:null,selection:null}))damage(d,k,v,run)
 for(const [k,v] of Object.entries({words:1,units:1,guards:1,record_hash:'00',errors:1,page_hashes:[]}))damage(s0,k,v,run)
 damage(s0.decisions,s0.decisions.length-1,x.at(-1)[3]-1,run)
 damage(d.identity,'management',1,run)
 damage(d.samples[0],'limit',435,run)
 reject(()=>c.verify(raw,null,q,key,null))
 damage(s0,'page_hashes',s0.page_hashes.slice().reverse(),run)
}
ok.equal(m,491);ok.equal(count,m)
console.log('Synthetic replays',list.length,'rejections per implementation',m,'no device records')
