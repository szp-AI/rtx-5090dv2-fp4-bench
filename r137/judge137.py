"""Compare every chosen graph to two independent baselines and its identical direct chain."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base137 import fit,classic as c,need,graph
import plan137 as p
def activity(rows,tag):
    right=[v for v in rows if v['tag']==tag]
    need(len(right)==48,'panel')
    clocks=[sum(r[m] for r in right) for m in c.TIMES]
    charged=sum(r['checked_ns']-r['include_start'] for r in right)
    issue=sum(r['submitted_ns']-r['submit_ns'] for r in right)
    return dict(compute_ns=clocks,issue_ns=issue,checked_ns=charged,driver_calls=sum(v['submissions'] for v in right),
        nodes=sum(v['launches'] for v in right),ops=len(right)*p.OPS,tops=[len(right)*p.OPS/(1000*q) for q in clocks])
def measure(blocks,setup):
    rows=sum(blocks,[])
    fixed={t:activity(rows,t) for t in sorted({v['tag'] for v in rows})}
    out={}
    for t in fixed:
        if t not in graph.GRAPHS:continue
        direct=graph.tag(t)
        q,d=fixed[t],fixed[direct]
        need(q['nodes']==d['nodes'] and q['driver_calls']==48 and d['driver_calls']==d['nodes'],'matched work')
        benefit=[b-a for b,a in zip(d['compute_ns'],q['compute_ns'],strict=True)]
        # Charge every graph in the session once, including the controls.
        batches=[(setup//v)+1 if v>0 else None for v in benefit]
        out[t]=dict(direct=direct,saving_ns=benefit,host_issue_reduction_ns=d['issue_ns']-q['issue_ns'],
            observed_saving_ns=d['checked_ns']-q['checked_ns'],batches_to_offset_all_setup=batches)
    return dict(tags=fixed,paired=out)
def analyze(rows,sound,setup):
    plain=rows[p.FIRST:p.DRAW]
    late=rows[p.DRAW:p.PROFILE]
    names=p.select(plain)
    pairs=p.pairs(names)
    held=[[[] for _ in pairs] for _ in range(6)]
    for i in range(6):
        for j,h in c.probes(i):
            row=late[i*144+j]
            need(row['tag'] in pairs[h] and row['phase']=='draw' and row['index']==3+i and row['slot']==j,'draw attribution')
            held[i][h].append(row)
    results=[];passed=[]
    for n,t in enumerate(names):
        positions=pairs[n*3:n*3+3]
        blocks=[c.extract(plain,i,n) for i in range(6)]
        sums=fit.describe(sum(blocks,[]),p.PANELS[n])
        calibrated=[fit.calibration(block,positions) for block in blocks]
        tests={}
        for j,(b,k) in enumerate(positions):
            tests[fit.key(b,k)]={f:fit.legacy.stats([
                fit.legacy.draw_metric(b,k,block,held[i][n*3+j],f) for i,block in enumerate(blocks)]) for f in c.TIMES}
        rivals=p.BASE+[graph.tag(t)]
        need(rivals==[b for b,k in positions],'comparators')
        joint=fit.gate(t,rivals,sums,calibrated,tests)
        choice=sound and joint['pass_gate']
        if choice:passed.append(t)
        results.append(dict(nomination=t,all_controls=joint,balances=calibrated,holdout=tests,
                            measures=measure(blocks,setup),qualifies=choice))
    return dict(panels=results,qualified=passed,continuous_result=None)
