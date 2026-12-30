'use strict'
// Independent reverse allocation and forward sweep of changes on a doubled axis.
// Integer positions are tested separately from the open cells on either side.
const assert = require('node:assert/strict')
const int = a => Number.isSafeInteger(a) && Math.abs(a)<2**48
function offsets(parts,t,v,unit,limit=8191) {
  assert(int(unit)&&unit>0&&int(limit)&&limit>0&&parts.length>0)
  const mass=parts.length*unit
  assert(t.length===v.length+1 && v.length>0 && t.every(int) &&
         v.every((x,i)=>int(x)&&x>=0&&t[i+1]>t[i]) &&
         mass<2**52 && v.reduce((a,b)=>a+b,0)===mass)
  const starts=[],ends=[],groups=new Map(),bins=[]
  for(const [s,e] of parts){
    assert(int(s) && int(e) && s<e)
    starts.push(s); ends.push(e)
    const key=s+'/'+e
    if(!groups.has(key))groups.set(key,{s,e,n:0})
    groups.get(key).n+=unit
  }
  starts.sort((a,b)=>b-a);ends.sort((a,b)=>b-a)
  // From the right, counts already observed need enough finishing jobs,
  // and jobs in the remaining prefix need sufficiently early starts.
  let lo=-Infinity,hi=Infinity,suffix=0
  for(let i=t.length-1;i>=0;i--){
    if(suffix)lo=Math.max(lo,t[i]-ends[Math.floor((suffix-1)/unit)])
    if(suffix<mass)hi=Math.min(hi,t[i]-starts[Math.floor(suffix/unit)])
    if(i&&v[i-1])bins.push([2*t[i-1],2*t[i],v[i-1]])
    if(i)suffix+=v[i-1]
  }
  const result = (state,single_map,ranges)=>({prefix:[lo,hi],single_map,ranges,state})
  if(lo>=hi)return result('empty_prefix',false,[])
  const jobs=Array.from(groups.values()).sort((a,b)=>b.e-a.e || b.s-a.s)
  const first=2*lo+1,last=2*hi-1
  function fixed(L,R){
    const heap=[]
    let j=0,stop=last
    function put(x){
      let i=heap.length
      while(i>0){
        const p=Math.floor((i-1)/2)
        if(heap[p].s>=x.s)break
        heap[i]=heap[p];i=p
      }
      heap[i]=x
    }
    function take(){
      const best=heap[0],key=heap.pop()
      if(heap.length){
        let i=0
        while(i*2+1<heap.length){
          let p=i*2+1
          if(p+1<heap.length&&heap[p+1].s>heap[p].s)p++
          if(key.s>=heap[p].s)break
          heap[i]=heap[p];i=p
        }
        heap[i]=key
      }
      return best
    }
    for(const [x,y,count] of bins){
      while(j<jobs.length&&2*jobs[j].e+L>x)put(jobs[j++])
      let remaining=count
      while(remaining){
        if(!heap.length)return null
        const row=take(),upper=y-2*row.s-1
        if(upper<R)return null
        stop=Math.min(stop,upper)
        const a=Math.min(remaining,row.n)
        if(row.n>a)put({s:row.s,e:row.e,n:row.n-a})
        remaining-=a
      }
    }
    assert(j===jobs.length&&!heap.length&&stop>=R)
    return stop
  }
  if(fixed(first,last)!==null)return result('fixed',true,[[lo,hi]])
  const tails=Array.from(new Set(ends)),raw=[]
  let probes=1
  // If even this point is impossible, losing links cannot help.
  // Strictly after x-e the link to the bin beginning at x can appear.
  function nextGain(pos){
    let next=last+1
    for(const e of tails){
      let l=0,r=v.length
      while(l<r){
        const m=Math.floor((l+r)/2)
        if(2*(t[m]-e)+1<=pos)l=m+1
        else r=m
      }
      if(l<v.length)next=Math.min(next,2*(t[l]-e)+1)
    }
    assert(next>pos)
    return next
  }
  for(let d=first;d<=last;){
    if(++probes>limit)return result('unresolved',false,null)
    const stop=fixed(d,d)
    if(stop===null)d=nextGain(d)
    else {
      if(raw.length&&raw.at(-1)[1]+1===d)raw.at(-1)[1]=stop
      else raw.push([d,stop])
      d=stop+1
    }
  }
  const ranges=raw.map(([a,b])=>{
    assert(a%2!==0&&b%2!==0)
    return [(a-1)/2,(b+1)/2]
  })
  return result(!ranges.length?'empty':
    (ranges.length===1&&ranges[0][0]===lo&&ranges[0][1]===hi?'variable':'partial'),false,ranges)
}
module.exports={offsets}
