'use strict';
// Independent reconstruction using UTC second buckets and the verified energy bounds.
const fs=require('node:fs'),assert=require('node:assert/strict'),z=require('node:zlib');
const power=require('./power_independent.cjs');
const B=1000000000n,D=86400n*B,bound=50000000n;
const read=p=>JSON.parse((p.endsWith('.gz')?z.gunzipSync(fs.readFileSync(p)):fs.readFileSync(p)).toString());
const source=require('./prl_source.cjs');
function check(data,epoch,x,a,y,b,sec,Q,S,demo=false){
    const sealed=source.checked(data,epoch,demo);
    assert.equal(sec-epoch,BigInt(sealed.plan.additional));
    const start=BigInt(data.parts[0].reports[0][0])+epoch,end=BigInt(data.parts.at(-1).reports.at(-1)[0])+epoch;
    power.verify(x,y,a,b,Q,sec*B);
    const point=Q.elapsed_day;
    const edge=(arr,t,i,j)=>{
        const low=t[i]-arr[i][3]+arr[i][1]-bound,high=t[j]+bound;
        assert(low<high&&high-low<5n*B);
        for(let k=0;k<t.length;k++){
            if(k<i)assert(t[k]<low-bound);
            if(k>j)assert(t[k]>high+bound);
            if(i<=k&&k<=j+1){
                const gap=t[k]-t[k-1],err=gap-arr[k][3]+arr[k-1][3];
                assert(gap>0n&&err<=bound&&err>=-bound)
            }
        }
        return [low,high]
    };
    const [lo,hi]=edge(x,a,point.left,point.left),[r,s]=edge(y,b,...point.right);
    assert(b.every(u=>u>hi)&&a.every(u=>u<r));
    assert((start+6n)*B<lo&&s<(end-6n)*B);
    const hist=new Map(),kept=new Map();
    for(const t of sealed.included){const time=epoch+BigInt(t);kept.set(time,(kept.get(time)||0)+1)}
    for(const p of data.parts)for(const [t,k] of p.outcomes)if(k==='ok'){
        const sec=epoch+BigInt(t);
        hist.set(sec,(hist.get(sec)||0)+1)
    }
    function count(start,end,bag=hist){
        let value=0;for(let i=start;i<=end;i++)value+=bag.get(i)||0;
        return value
    }
    const amounts=[0n,1n,5n].map(g=>[count(hi/B+1n+g,r/B-1n-g),count(lo/B-g,s/B+g)]);
    const backed=[0n,1n,5n].map(g=>[count(hi/B+1n+g,r/B-1n-g,kept),count(lo/B-g,s/B+g,kept)]);
    const q=Q.whole;
    const v={schema:'prl-board-elapsed-2',plan:sealed.plan,seconds:86400,goal:400,work:2**53,
        elapsed_supported:backed,utc_confirmed:count(sec+1n,sec+86400n,kept),
        utc_duration_ns:[Number(r-hi),Number(s-lo)],edge_width_ns:[Number(hi-lo),Number(s-r)],
        utc_accepted:count(sec+1n,sec+86400n),elapsed_accepted:amounts,extra_second_errors:[0,1,5],
        energy_mJ:point.energy_mJ,utc_energy_mJ:Q.utc_window.energy_mJ,utc_elapsed_ns:Q.utc_window.elapsed_ns,
        matched_limit_coverage:Q.all_limits_sampled_400,samples:q.map(t=>t.samples),missing:q.map(t=>t.missing),
        deviations:q.map(t=>t.limit_deviations),worst_gap_ns:q.map(t=>t.max_gap_ns),
        min_temp_C:Math.min(...q.map(t=>t.min_C)),peak_temp_C:Math.max(...q.map(t=>t.max_C)),
        max_instant_mW:Math.max(...q.map(t=>t.peak_instant_mW)),max_average_mW:Math.max(...q.map(t=>t.peak_average_mW)),
        jumps:Q.calibration.cuts};
    assert.deepEqual(v,S);
    return amounts.map(([n,m],i)=>[n,m,BigInt(backed[i][0])*2n**53n>=400000n*D,BigInt(m)*2n**53n>=400000n*D])
}
if(require.main===module){
    const [log,epoch,f,g,secs,file,out]=process.argv.slice(2);
    const [x,a]=power.load(f,1e9),[y,b]=power.load(g,999713000);
    const demo=process.argv[9]==='--synthetic';
    console.log(demo?'SYNTHETIC':'Reconstructed counts and thresholds',check(source.src(log),BigInt(epoch),x,a,y,b,BigInt(secs),read(file),read(out),demo))
}
module.exports={check};

