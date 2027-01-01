'use strict'
const a=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs')
const {schedule}=require('./rot_order.cjs'),{check}=require('./rot_weights.cjs')
const data=key=>JSON.parse(fs.readFileSync(path.join(__dirname,'rot_'+key+'.json')))
const plan=data('weights'),seq=schedule('six').slice(6)
check(plan)
const plain=Array.from({length:12},(_,i)=>({den:12,
 weights:seq.slice(i*84,i*84+84).filter(t=>t[0]==='probe').map(x=>x[3]==='pick'?2:1)}))
const cases={schema:'synthetic-prior-1',base_ns:124000000,example_extra_ns:7000000,patterns:{},observation:null}
for(const lags of [[7],[8],[12],[16],[8,16]]){
 const n=seq.map((s,i)=>lags.filter(d=>i-d>=0&&seq[i-d][3]==='pick').length)
 const by_axis={},cutoffs=[]
 for(const [name,x]of Object.entries({raw:plain,...plan.plans})){
    const first_ns=[],example_ppm_floor=[]
    for(const side of [0,1]){
       let denom=1n
       for(let i=side;i<12;i+=2)denom*=BigInt(x[i].den)
       const amount=[0n,0n]
       for(let i=side;i<12;i+=2){
          let p=0
          for(let u=i*84;u<(i+1)*84;u++){
             if(seq[u][0]!=='probe')continue
             const j=Number(seq[u][3]==='pick')
             amount[j]+=BigInt(n[u])*BigInt(x[i].weights[p++])*(denom/BigInt(x[i].den))
          }
          a.equal(p,18)
       }
       function totals(t){return amount.map(v=>124000000n*6n*denom+v*t)}
       function passes(t){const [ref,test]=totals(t);return ref*25000n>test*25561n}
       let hi=1n<<512n,lo=0n
       a(amount.every(y=>y>=0n)&&denom<(1n<<400n))
       let first=null
       if(passes(hi)){
         while(lo+1n<hi){const mid=(lo+hi)/2n;if(passes(mid))hi=mid;else lo=mid}
         first=Number(hi);a(Number.isSafeInteger(first)&&!passes(hi-1n))
       }
       const [l,r]=totals(7000000n)
       const ppm=l*1000000n/r-1000000n
       first_ns.push(first);example_ppm_floor.push(Number(ppm));cutoffs.push(first)
    }
    by_axis[name]={first_ns,example_ppm_floor}
 }
 cases.patterns[lags.join('+')]={by_axis,all_ns:cutoffs.includes(null)?null:Math.max(...cutoffs)}
}
a.deepEqual(cases,data('bias'))
console.log('Replayed five synthetic delay patterns at single-nanosecond boundaries')
