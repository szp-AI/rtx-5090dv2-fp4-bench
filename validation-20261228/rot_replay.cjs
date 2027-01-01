'use strict'
// Portable second reader. The local machine seal is checked separately by Python.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),z=require('node:zlib')
const pub=fs.existsSync(path.join(__dirname,'bound_screen.py'))?__dirname:path.resolve(__dirname,'../public')
const base=k=>require(path.join(pub,k+'.cjs'))
const order=base('rot_order'),gate=base('rot_signal'),weights=base('rot_weights')
const bp=base('bound_pair'),limits=base('pair_limits'),{meter,natural,checked}=require('./rot_meter.cjs')
const hash=order.digest
const raw=(folder,k)=>fs.readFileSync(path.join(folder,k))
const read=(folder,k)=>JSON.parse(k.endsWith('.gz')?z.gunzipSync(raw(folder,k)):raw(folder,k))
const canonical=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?
   Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)
const digest=x=>hash(canonical(x))
const schema='heldout-rotation-1',ops=70093866270720n,words=4177920
const modes=['six','mosaic'],labels=['q0','q0_repeat']
const arm=m=>{a(modes.includes(m));return base(m+'_dual').build()}
function locked(){
 const pilot=read(pub,'bound_plan.json')
 const source={}
 const own='rot_run.py rot_trial.py rot_meter.cjs rot_replay.cjs rot_copy.py'.split(' ')
 const shared=('bound_plan.json bound_pair.cjs pair_limits.py pair_limits.cjs fp_route.py '+
     'rot_order.py rot_order.cjs rot_order.json rot_weights.py rot_weights.cjs rot_weights.json '+
     'rot_deck.py rot_inputs.json rot_signal.py rot_signal.cjs').split(' ')
 const binding='bound_pair.py bound_screen.py card_scope.py engine_scope.py adapter_match.py'.split(' ')
 for(const k of own)source[k]=hash(raw(__dirname,k))
 for(const k of shared.concat(binding))source[k]=hash(raw(pub,k))
 checked(pilot.runner,binding)
 for(const k of binding)a.equal(source[k],pilot.runner[k])
 a.equal(pilot.schema,'target-witness-1')
 const plans={}
 for(const m of modes){
   const {plan,id}=arm(m),candidates=order.possible(m),sequence={}
   a.equal(pilot.plans[m],id);checked(plan.arms,['q0',...candidates])
   a(plan.words===words&&BigInt(plan.ops)===ops&&plan.max_seconds===175)
   for(const k of candidates)sequence[k]=digest(order.schedule(m,k))
   plans[m]={candidates,sequence,pilot:id}
 }
 const lock={schema,plans,source,power_limit_W:400,section:[512,100],max_seconds:175,
    stop_before_seconds:173,lead:3,inputs:6,matched:[11,15],ops:Number(ops),words,qualification:null}
 a.equal(raw(__dirname,'rot_trial.json').toString(),canonical(lock))
 return lock
}
function binding(mode,choice,source,proof){
 const pick=choice.proposed
 a(modes.includes(mode)&&mode===choice.mode&&order.possible(mode).includes(pick))
 a.equal(pick,choice.ranking[0]);a.equal(choice.qualification,null)
 return {family:mode,pick,capture:hash(source),scope:digest(proof),choice:digest(choice)}
}
function plan(prior){
 checked(prior,'family pick capture scope choice'.split(' '))
 for(const k of ['capture','scope','choice'])a(/^[a-f0-9]{64}$/.test(prior[k]))
 const {family:m,pick:k}=prior,q=locked(),seq=order.schedule(m,k)
 a(order.possible(m).includes(k))
 const {plan:p}=arm(m),exposure=order.audit(m,k,seq)
 a.equal(exposure.sequence_sha,q.plans[m].sequence[k])
 const arms={q0:p.arms.q0,[k]:p.arms[k]},sources={...p.source,...q.source}
 a.notEqual(arms.q0.image,arms[k].image)
 return {locked:digest(q),schema,prior,exposure,arms,sources,max_seconds:175,stop_before_seconds:173}
}
function rate(n,t){a(natural(t)&&t>0);return Number(BigInt(n)*ops/BigInt(t))}
function score(rows,mode,pick){
 const by_tag={},directions=[],relative_counts={raw:0,matched:0,inputs:0}
 const pool=rows.filter(r=>r.phase==='probe')
 a.equal(pool.length,216)
 for(const tag of [...labels,pick]){
   const batch=pool.filter(r=>r.tag===tag)
   a.equal(batch.length,72)
   const totals={wall_ns:0,event_ns:0,including_ns:0},milli={}
   for(const r of batch){
     totals.wall_ns+=r.wall_ns;totals.event_ns+=r.event_ns
     totals.including_ns+=r.checked_ns-r.include_start
   }
   for(const k in totals)milli[k]=rate(288,totals[k])
   by_tag[tag]={jobs:288,totals,milli}
 }
 function both(q,name){
   const result={}
   for(const k of labels){
     const v=result[k]=gate.compare(q,pick,k)
     relative_counts[name]+=Number(v.wall_ns.relative)+Number(v.event_ns.relative)
   }
   return result
 }
 for(const side of [0,1]){
   const q=pool.filter(r=>r.side===side),by_input=[]
   for(let i=2;i<=7;i++)by_input.push(both(q.filter(r=>r.index===i),'inputs'))
   directions.push({all:both(q,'raw'),by_input})
 }
 const matched=weights.evaluate(rows,mode,pick)
 for(const k in matched)for(const v of Object.values(matched[k]))for(const x of v)
    if(x.relative)relative_counts.matched++
 const body_ns=rows.at(-1).checked_ns-rows.at(-1008).include_start
 return {by_tag,directions,matched,relative_counts,body_ns,body_milli:rate(4032,body_ns),body_jobs:4032,qualification:null}
}
function check(d,prior,sim=false){
 const p=plan(prior),{family:mode,pick}=prior
 const fields=('schema kind plan prior sources arms readback complete rows device_capacity end_ns samples checkpoints rechecks '+
               'seen final_check after_release gpu_clients pdh_pair pdh_spacing').split(' ')
 checked(d,sim?fields.concat('fixture'):fields)
 a.equal(d.fixture,sim?true:undefined);a.equal(d.kind,sim?'simulation':'observation')
 a.equal(d.schema,schema);a.equal(d.complete,true);a.equal(d.plan,digest(p))
 a.deepEqual(d.prior,prior);a.deepEqual(d.sources,p.sources);a.deepEqual(d.arms,p.arms)
 const capacity={}
 checked(d.device_capacity,['q0',pick])
 for(const name of ['q0',pick]){
    const g=p.arms[name],n=d.device_capacity[name]
    a(natural(n)&&n>=1&&n<=32&&n*g.nt<=1536&&n*g.nt*g.reg<=65536)
    capacity[name]={blocks_if_even:g.grid/170,warps_per_block:g.nt/32,max_active_blocks_per_sm:n,measured_overlap:null}
 }
 const known=order.audit(mode,pick,d.rows.map(r=>[r.phase,r.index,r.side,r.tag,r.count]))
 a.deepEqual(known,p.exposure)
 const returns=d.rows.flatMap((r,j)=>Array.from({length:r.count},(_,i)=>[j,r.index,i]))
 const readback={schema:'host-invert-1',jobs:returns.length,bytes:returns.length*(words*4+32768),
                trace:digest(returns),additional_device_calls:0}
 a.deepEqual(d.readback,readback)
 const stricter_mismatches=gate.clocks(d.rows),trace=meter(d)
 a.equal(d.rows.reduce((u,r)=>u+r.words,0),known.words)
 return {kind:d.kind,schema,pick,mode,plan:d.plan,capacity,known,readback,stricter_mismatches,...trace,
         score:score(d.rows,mode,pick),qualification:null}
}
function proof(d,capture,scope){
 const q=read(pub,'bound_plan.json'),c=d.checkpoints,r=d.pdh_pair.reads
 const checkpoints=[0,12,13,c.length-1,c.length].map((stop,i)=>{
   const n=stop?c[stop-1][1]:-1
   a(!stop||n>=0)
   const at=r.filter(k=>k[0]<=n).length
   return [['locked','idle','active','before_release','released'][i],stop,at]
 })
 const expected={schema:q.schema,mode:d.prior.family,kind:d.kind,plan:d.plan,runner:q.runner,
                capture,checkpoints,target:scope.target}
 a.deepEqual(scope,expected)
 const out=bp.guards(scope.target,r)
 a.equal(out.reads,limits.check('scope',d,scope))
 return out
}
function review(source,scope,prior,sim=false){
 const d=JSON.parse(z.gunzipSync(source)),capture=hash(source)
 const out=check(d,prior,sim)
 return {...out,capture,witness:proof(d,capture,scope),scope:digest(scope)}
}
function verify(mode,pilot,folder){
 a(modes.includes(mode))
 for(const home of [pilot,folder])a(!fs.existsSync(path.join(home,'partial.json.gz')))
 const choice=gate.verify(mode,pilot,read(pilot,'choice.json'))
 const prior=binding(mode,choice,raw(pilot,'observed.json.gz'),read(pilot,'scope.json.gz'))
 const out=review(raw(folder,'observed.json.gz'),read(folder,'scope.json.gz'),prior)
 a.deepEqual(out,read(folder,'summary.json'))
 return out
}
if(require.main===module){
 if(process.argv.length===2)console.log('No GPU access',digest(locked()))
 else{
   a.equal(process.argv.length,5)
   const r=verify(...process.argv.slice(2))
   console.log('Comparison only',r.mode,r.pick,r.known.words,r.score.relative_counts,'local seals checked separately')
 }
}
module.exports={digest,locked,binding,plan,score,check,proof,review,verify}
