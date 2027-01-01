'use strict'
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict')
const hash=x=>require('node:crypto').createHash('sha256').update(JSON.stringify(x)).digest('hex')
function plus(x,y){return x.map((v,i)=>v+y[i])}
const scale=(x,n)=>x.map(v=>v*n)
function lowest(list){return [0,1,2].map(i=>Math.min(...list.map(row=>row[i])))}
function options(k){
 const all=[]
 for(let r=1;r<=8;r++)for(let c=1;c<=8;c++){
   if(r>k||c>k||r*c<k||(k===12&&r+c===7))continue
   all.push({r,c,measures:[r+c,4*(r+c)+r+1,128*(r+c)+r+1]})
 }
 return all
}
function panelCost(h){
 const candidates=[]
 function visit(k,cells,rectangles,exact,total){
    if(cells>64||rectangles>4||exact>4)return
    if(k===h){
       // All rows occupied by four 2x5 rectangles exclude any additional width-four row.
       if(rectangles===4)total=plus(total,[0,exact,exact])
       candidates.push(total)
       return
    }
    const next=(v,m,r,t)=>visit(k+1,cells+v,rectangles+r,exact+t,plus(total,m))
    next(10,[10,45,1285],1,0)
    next(11,[9,42,1158],0,0)
    next(12,[7,32,900],0,1)
    next(12,[8,35,1027],0,0)
 }
 visit(0,0,0,0,[0,0,0])
 return lowest(candidates)
}
function certificate(){
 const price=[...Array(13)].map((_,k)=>k?lowest(options(k).map(x=>x.measures)):null)
 const signatures=new Map()
 for(let mask=0;mask<2048;mask++){
   const degrees=[]
   let prev=0
   for(let j=1;j<=12;j++)if(j===12||(mask>>(j-1))&1){
      degrees.push(j-prev);prev=j
   }
   const bound=degrees.map(k=>price[k]).reduce(plus)
   const mass=degrees.reduce((s,k)=>s+(k<=4?k*2:12-k),0)
   const left=scale(bound,12),right=plus([96,420,12324],scale([2,11,259],mass))
   left.forEach((v,i)=>a(v>=right[i]))
   const sorted=degrees.sort((a,b)=>b-a)
   signatures.set(sorted.join(),[sorted,mass,bound])
 }
 const rows=[...signatures.values()].sort(([x],[y])=>{
    for(let i=0;i<Math.min(x.length,y.length);i++)if(x[i]!==y[i])return y[i]-x[i]
    return 0
 })
 a.equal(rows.length,77)
 const equality=rows.filter(([,m,t])=>12*t[0]===96+2*m&&12*t[1]===420+11*m&&12*t[2]===12324+259*m).map(v=>v[0])
 const compact=rows.filter(([,m,[v,w,d]])=>v<=9||w<=45||d<1285).map(v=>v[0])
 a.deepEqual(compact,[[12],[11,1],[10,2]])
 const peak=plus(price[10],price[2])
 a.deepEqual(peak,[10,45,1285])
 const legal=[]
 for(const x of options(10))for(const y of options(2))if(x.measures[1]+y.measures[1]<=45)legal.push([x.r,x.c,y.r,y.c])
 a.deepEqual(legal,[[2,5,1,2]])
 // 64 = (twelve times an integer) + S - L, where S sums chunks of
 // size at most four, and L sums complements of larger chunks.
 let mass=Infinity
 for(let chunks=0;chunks<=12;chunks++)for(let S=0;S<=64;S++){
    const L=12*chunks+S-64
    if(L>=0)mass=Math.min(mass,L+2*S)
 }
 a.equal(mass,8)
 a.equal(Math.floor(32/7),4)
 const totals=plus(plus(scale([7,32,900],2040),scale(price[12],680)),scale([2,11,259],340))
 const primary=Array.from({length:7},(_,h)=>panelCost(h))
 // Dynamic program over all counts of primary warps across 510 panels.
 const best=[]
 for(const dim of [0,1,2]){
   let z=[0]
   for(let i=0;i<510;i++){
     const next=Array(Math.min(2720,z.length-1+6)+1).fill(Infinity)
     for(let k=0;k<z.length;k++)for(let j=0;j<=6&&k+j<next.length;j++){
         next[k+j]=Math.min(next[k+j],z[k]+primary[j][dim])
     }
     z=next
   }
   best.push(z[2720])
 }
 return {partitions:77,certificate:hash(rows),equality,panel_mass:mass,limit_7:2040,
   compact_partitions:compact,primary,minima:{sum:totals,peak:best},least_peak:peak}
}
function owner(mode,p,r,c){
 const bundle=Math.floor(p/3),slot=p%3
 if(mode==='sum'){
    if(r<6)return [4*p+2*Math.floor(r/3)+(c>>2),4*(r%3)+c%4]
    if(slot<2){
      if(c<6)return [2040+2*bundle+slot,6*(r-6)+c]
      return [2380+2*bundle+slot,8+(r-6)*2+c-6]
    }
    return [2380+2*bundle+(c>>2),4*(r-6)+c%4]
 }
 if(slot===2){
    if(c>=5)return [1700+2*bundle+(r>>2),3*(r%4)+c-5]
    return [2040+4*bundle+(r>>1),5*(r%2)+c]
 }
 const i=2*bundle+slot
 if(r<6)return [i*4+(r>=3?2:0)+(c>>2),4*(r%3)+c%4]
 if(c<6)return [1360+i,(r-6)*6+c]
 return [2040+4*bundle+2*slot+r-6,10+c-6]
}
function geometry(mode){
 const vectors=Array.from({length:2720},()=>Array(12).fill(-1))
 for(let cell=0;cell<32640;cell++){
    const [w,i]=owner(mode,cell>>6,(cell>>3)%8,cell%8)
    a.equal(vectors[w][i],-1)
    vectors[w][i]=cell
 }
 const out={shape:{},totals:[0,0,0],peak:[0,0,0],mapping:hash(vectors)}
 for(const v of vectors){
    a(v.every(k=>k>=0))
    const A=new Set(v.map(k=>k>>3)),B=new Set(v.map(k=>(k>>6)*8+k%8)),panels=new Set(v.map(k=>k>>6))
    const key=A.size+'+'+B.size+'/'+panels.size
    out.shape[key]=(out.shape[key]||0)+1
    const g=A.size+B.size,h=A.size+panels.size,cost=[g,g*4+h,g*128+h]
    out.totals=plus(out.totals,cost)
    out.peak=cost.map((n,i)=>Math.max(n,out.peak[i]))
 }
 return out
}
function verify(){
 const proof=certificate(),plans={}
 for(const key of ['sum','peak']){
    plans[key]=geometry(key)
    a.deepEqual(plans[key].totals,proof.minima[key])
 }
 a.deepEqual(plans.peak.peak,proof.least_peak)
 const words=510*8192,instructions=words/128*65536,operations=instructions*32768
 const out={schema:'warp12-geometry-1',hardware:null,words,instructions,operations,plans,proof}
 a.deepEqual(out,JSON.parse(fs.readFileSync(path.join(__dirname,'warp12_geometry.json'))))
 return out
}
if(require.main===module)console.log('CPU geometry with reverse owners',verify().proof.minima)
module.exports={owner,geometry,verify}
