'use strict'
// Recreate the input order, serial controls, fixed positions, draw pools and exact comparison from scratch.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex')
const bytes=fs.readFileSync(path.join(__dirname,'plan143.json'))
const tag='f5c841c4922aca5f77d121d2b2b0158430afa5c05997598067c422fa8e5009ef'
assert.equal(hash(bytes),tag)
const q=JSON.parse(bytes)
const high=['a60','a69','xv32O3'],all=['Q',...high.flatMap(t=>['A/','S/','P/'].map(c=>c+t))]
const labels=k=>['Q','A/'+k,'S/'+k,'P/'+k],hold=[3,4,5,6,7,8]
const expected=['wall_ns','inside_ns','event_ns']
function square(seq,j){
 const row=seq.length===10?[0,1,9,2,8,3,7,4,6,5]:[0,1,3,2]
 return row.map(i=>seq[(i+j)%seq.length])
}
function numbers(n){return Array.from({length:n},(_,i)=>i)}
function checkPlan(){
 assert.deepEqual(q.clocks,expected)
 assert.deepEqual(q.initial.slice(0,30),['layout','warm','warm'].flatMap((phase,i)=>all.map(t=>[phase,i,t])))
 assert.deepEqual(q.initial.slice(30),numbers(10).flatMap(j=>square(all,j).map(t=>['qualify',1+j%2,t])))
 for(const [i,row] of q.bundles.entries()){
  const order=[3,4,6,8]
  const use=i<3?[[0,0,0,0],[1,2,1,2],[2,1,2,1]][i]:order.map(j=>3+(i+j)%6)
  assert.deepEqual(row,use)
 }
 assert.deepEqual([q.count,q.launches,q.numerical_words,q.packet_ops],[610,2440,2440*4177920,4*70093866270720])
 const fp=q.arms.q0
 for(const [k,z] of Object.entries(q.arms)){
  assert.equal(z.nt*z.grid*z.width*2048,q.per_job_tensor)
  assert.equal(z.nt*z.reg,z.min_registers)
  assert.equal(q.per_job_tensor*32768*4,q.packet_ops)
  if(k==='q0')continue
  assert.equal(q.registers[k],z.nt*z.reg+fp.nt*fp.reg)
  assert.equal(q.registers[k]<=65536,k!=='xv32O3')
 }
 for(const name of all){
   const [code,t]=name.split('/')
   const w=code==='Q'?'q0':t
   assert.deepEqual(q.packets[name],[w,code==='A'?w:'q0',w,w])
 }
 for(const k of high){
  const group=labels(k)
  const fixed=numbers(8).flatMap(r=>hold.flatMap(i=>square(group,i+r+1).map(t=>['fixed',i,t])))
  const pool=numbers(16).flatMap(r=>numbers(6).flatMap(j=>numbers(3).map(h=>[3+(r+j)%6,group[(r+j+h)%3],group[3]])))
  assert.deepEqual(q.program[k],{fixed,draw:pool})
 }
 let n=1n,sum=0n
 for(let k=0;k<=32;k++){
  sum+=n
  n=n*BigInt(96-k)/BigInt(k+1)
 }
 assert.equal(String(sum),q.threshold.tail_numerator)
 assert.equal(String(1n<<96n),q.threshold.tail_denominator)
 assert(sum*1000n<1n<<96n&&(sum+n)*1000n>1n<<96n)
 return tag
}
function gcd(a,b){while(b){[a,b]=[b,a%b]}return a}
function pair(n,d){
 const g=gcd(n,d)
 return [n/g,d/g]
}
function add([x,y],[u,v]){return pair(x*v+y*u,y*v)}
function equalWeight(arr){
 const [s,m]=arr.reduce(add,[0n,1n])
 return pair(s,m*6n)
}
function passes([x,y],[u,v]){return 102244n*x*v<100000n*u*y&&x*23117824n<BigInt(q.packet_ops)*10n*y}
const by=(a,b)=>{for(const i of [0,1,2])if(a[i]!==b[i])return a[i]-b[i];return 0}
function extract(row,head){
 assert(Array.isArray(row));assert.equal(row.length,6)
 assert.deepEqual(row.slice(0,3),head)
 const v=row.slice(3)
 for(const n of v)assert(Number.isSafeInteger(n)&&n>0&&n<1400000000)
 assert(v[0]>=v[1]&&v[2]<1200000000)
 return v
}
function state(){return [0,0,0,0]}
function update(item,t){item[0]++;for(let j=0;j<3;j++)item[j+1]+=t[j]}
function check(data,bits,admissible){
 assert(Array.isArray(data)&&data.length===610&&Array.isArray(bits)&&bits.length===288)
 assert.equal(typeof admissible,'boolean')
 const qualification=Object.fromEntries(all.map(t=>[t,[0,0,0]]))
 for(const [i,pat] of q.initial.entries()){
  const v=extract(data[i],pat)
  if(i>=30)v.forEach((x,j)=>qualification[pat[2]][j]+=x)
 }
 const rank=k=>{
  const v=qualification['P/'+k]
  return [Math.max(...v),v[0]+v[1]+v[2],high.indexOf(k)]
 }
 const candidate=high.slice().sort((a,b)=>by(rank(a),rank(b)))[0]
 const tags=labels(candidate),P=tags[3],order=q.program[candidate]
 const base=Object.fromEntries(hold.map(i=>[i,Object.fromEntries(tags.map(t=>[t,state()]))]))
 const draw=Object.fromEntries(hold.map(i=>[i,Object.fromEntries(tags.slice(0,3).map(t=>[t,[state(),state()]]))]))
 for(const [j,pat] of order.fixed.entries())update(base[pat[1]][pat[2]],extract(data[130+j],pat))
 const hit=Object.fromEntries(tags.slice(0,3).map(t=>[t,[0,0,0]]))
 for(const [j,[i,t,p]] of order.draw.entries()){
  const bit=bits[j]
  assert(bit===0||bit===1)
  const w=extract(data[322+j],['draw',i,bit?p:t])
  update(draw[i][t][bit],w)
  for(let a=0;a<3;a++){
   const faster=16*w[a]<base[i][t][a+1]+base[i][p][a+1]
   if(faster===Boolean(bit))hit[t][a]++
  }
 }
 let common=hold.slice(),eligible=admissible
 const comparisons={}
 for(const t of tags.slice(0,3)){
  const inputs=[],raw=[],means=[],votes=hit[t]
  const cells=hold.map(i=>[base[i][t],base[i][P],...draw[i][t]])
  const complete=cells.every(cell=>cell.every(z=>z[0]>0))
  for(const [j,groups] of cells.entries()){
   raw.push([hold[j],...groups])
   const better=([a,...v],[b,...w])=>a*b>0&&v.every((n,h)=>b*n-a*w[h]>=2600000*a*b)
   if(better(groups[0],groups[1])&&better(groups[2],groups[3]))inputs.push(hold[j])
  }
  let acceptable=complete&&votes.every(n=>n>=64)
  if(complete)for(const j of [1,2,3]){
    const m=numbers(4).map(r=>equalWeight(cells.map(c=>[BigInt(c[r][j]),BigInt(c[r][0])])))
    means.push(m.map(v=>v.map(String)))
    if(!passes(m[1],m[0])||!passes(m[3],m[2]))acceptable=false
  }
  common=common.filter(i=>inputs.includes(i))
  if(!acceptable)eligible=false
  comparisons[t]={raw,means,complete,votes,inputs,acceptable}
 }
 return {candidate,qualification,comparisons,common,admissible,eligible:eligible&&common.length>=5,
  independent_randomness_verified:false,duration_result:null}
}
module.exports={checkPlan,check,passes}
if(require.main===module)console.log('Quartet schedule',checkPlan())
