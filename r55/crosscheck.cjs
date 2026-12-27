'use strict'
// Independent count audit. Enumerate 1 ms starts at every bin crossing and
// every midpoint between consecutive crossings. Timestamps use half-ns units.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),a=require('node:assert/strict')
const read=p=>JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,p+'.json.gz'))))
const d=read('plan'),old=read('../r47/schedule').plans.pm_sampling.rows
a.equal(d.filtered,false);a.equal(d.device_capture,false)
const values=Object.entries(d.rows)
a.equal(values.length,2336)
const both=values.filter(([k])=>old[k])
a.equal(both.length,33)
for(const [k,v] of both)a.deepEqual(v,old[k])
const tag=x=>Array.from(x).sort().join('')
const orders=values.filter(([k])=>tag(k)===tag('EAHJQR'))
a.equal(orders.length,720)
for(const [k,v] of orders)a.deepEqual(v,[1,2368])
for(let i=0;i<64;i++){
 const head='EA'+Array.from('HJQGhj').filter((k,j)=>i&(1<<j)).join('')
 for(const suffix of ['','T','P','R','B','M','S','W','X','I','Y','V','C','D','F','N','TI'])
    a.equal(d.rows[head+suffix][0],1)
 for(const suffix of ['RB','L','TR','YR','PT'])a.equal(d.rows[head+suffix][0],2)
}
function trace(rows){
 const span=2000000,base=[0],sum=[0]
 for(const [dt,n] of rows){
    a(Number.isInteger(dt)&&dt>=16000&&dt<=16064&&Number.isInteger(n)&&n>=0)
    base.push(base.at(-1)+dt*2);sum.push(sum.at(-1)+n)
 }
 a.equal(sum.at(-1),356515840)
 const edge=Array.from(new Set(base.concat(base.map(x=>x-span)))).filter(x=>x>=0&&x+span<=base.at(-1)).sort((x,y)=>x-y)
 const starts=edge.concat(edge.slice(1).map((x,i)=>(x+edge[i])/2))
 let loose=0,conditional=0,hit=new Set(),pairs=new Set()
 for(const t of starts){
    let inside=0,whole=0,us=0,first=-1,last=-1
    for(let k=0;k<rows.length;k++){
       const n=Math.min(base[k+1],t+span)-Math.max(base[k],t)
       if(n<=0)continue
       if(first<0)first=k;last=k
       inside+=rows[k][1]
       if(base[k]>t&&base[k+1]<t+span){whole+=rows[k][1];us+=n}
    }
    pairs.add(first+','+last)
    loose=Math.max(loose,inside*32768)
    conditional=Math.max(conditional,Math.min(inside*32768,whole*32768+(span-us)*5000000))
    if(inside*32768>=3352e9)hit.add([first,last,(span-us)/2,Math.ceil(3352e9/32768)-whole].join(','))
 }
 // An arbitrary interval cannot exceed either its containing bins'
 // combined time or their work divided by the target rate.
 let longest=0n,most=0
 for(let j=1;j<base.length;j++){
    for(let i=0;i<j;i++){
       const gross=BigInt(sum[j]-sum[i])*32768n
       const duration=(base[j]-base[i])/2
       const full=BigInt(duration)*3352000n
       const bound=gross<full?gross:full
       if(gross>=full)most=Math.max(most,duration)
       // A window starting strictly before the end of its first bin must
       // reach strictly past the start of the final bin within its budget.
       const reaches=BigInt(base[i+1])*1676000n+bound>BigInt(base[j-1])*1676000n
       if(reaches&&bound>longest)longest=bound
    }
 }
 return [pairs.size,loose,conditional,Array.from(hit),most,Number(longest)]
}
const z=read('fp4_bins').map(trace)
a.deepEqual(z,[
 [475,3337712271360,3315919240704,[],928593,3337712271360],
 [475,3352528060416,3344464510976,['3,66,7372,3084412'],944593,3389801791488],
 [507,3351060414464,3321868059776,[],912559,3390229938176]
])
console.log('PM schedules, 916 bins, fractional endpoints and 3 duration bounds verified')
