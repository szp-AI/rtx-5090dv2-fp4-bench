"""Regression cases for the 216-position design. Timings below are synthetic."""
from pathlib import Path
from fractions import Fraction as F
from itertools import combinations
import sys,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import robust216 as r,sensitivity216 as s
from robust216 import need

def fake(effects=None):
    seq=r.expand();rows=[]
    effects=effects or [0]*6
    for k,a in enumerate(seq):
        i,p=divmod(k,36)
        phase=2*(i//3)+(p//18)
        history=int(seq[k-2:k] or '0')
        # Every input and direction can have different history biases.
        t=30000000+139997*i+(phase+1)*767*(p%18)**2+(1+i*i)*193*history+effects[int(a)]
        rows.append([i,p,r.ARMS[int(a)],True,t])
    return dict(format='r82-response-216-1',records=rows)

def rejected(func,*args):
    try:func(*args)
    except ValueError:return
    raise ValueError('invalid case accepted')
def test_input(doc):
    changes=[(0,1),(0,0.0),(1,False),(1,17),(2,True),(2,'0'),(3,1),(3,False),
             (4,0),(4,True),(4,1.0),(4,-1),(4,2**53)]
    for pos,v in changes:
        bad=copy.deepcopy(doc);bad['records'][0][pos]=v
        rejected(s.read_rows,bad)
    bad=copy.deepcopy(doc);bad['records'].pop(3)
    rejected(s.read_rows,bad)
    rejected(s.read_rows,dict(doc,device_claim=True))
    rejected(s.score,doc,-1)
    return len(changes)+3

def cross_check(doc):
    import subprocess
    items=[]
    for missing,spike,error in [([],None,None),([],197,0),([3],17,11),
          ([3,4],130,99),([3,4,6],171,0),([3,4,6,9,12,16],None,17)]:
        z=copy.deepcopy(doc)
        for k in missing:z['records'][k][-1]=None
        if spike is not None:z['records'][spike][-1]+=1000000
        items.append([z,s.score(z,error)])
    script=r.ROOT/'sensitivity216.cjs'
    subprocess.run(['node','--permission','--allow-fs-read='+str(r.ROOT),str(script),'--fixtures'],
        input=r.encode(items),check=True,timeout=45)

def raw_means():
    # Identical mathematical speeds. Assign a cost of 1 ms to input/history
    # combinations that are more frequent for q0 than path 2. Costs outside
    # the modeled direction (two first responses) are set to zero.
    from collections import Counter
    seq=r.expand();v=fake();keys=lambda k:(k//36,seq[k-2:k])
    support=lambda x:Counter(keys(k) for k,u in enumerate(seq) if u==x and k%18>=2)
    risky=support('0')-support('4')
    for k,t in enumerate(v['records']):
        t[4]=30000000+1000000*int(k%18>=2 and keys(k) in risky)
    mean=lambda t:F(sum(rec[4] for i,rec in enumerate(v['records']) if seq[i]==t),36)
    need(mean('0')-mean('4')==750000,'unadjusted bias')
    corrected=s.score(v)
    need(all(q['fitted_ns']=='0' for cell in corrected['cases'] for q in cell['estimates']),'history adjustment')

def main():
    q=r.proof()
    need(r.encode(q)+b'\n'==(r.ROOT/'robust216.json').read_bytes(),'public evidence')
    effects=[0,31000,-27000,14500,21111,-89000]
    true=[F(effects[i]-effects[j]) for i,j in r.PAIRS]
    doc=fake(effects)
    nbad=test_input(doc)
    raw_means()
    if '--node' in sys.argv:cross_check(doc)
    seq,values=s.read_rows(doc)
    report=s.score(doc,0)
    need(all(t['identified'] and t['largest_absolute_residual_ns']=='0' and all(
        a['conditional_ns']==[str(t0)]*2 for a,t0 in zip(t['estimates'],true)) for t in report['cases']),'clean signal')
    single=affected=hidden=missing=bounded=0
    for cell in q['cases']:
        g,d,h=[cell[k] for k in ('start','direction','strict')]
        pairs=cell['pairs']
        used={i for p in pairs for i in p}
        for i in range(g,g+3):
            for j in range(18):
                k=i*36+18*d+j
                trial=values[:];trial[k]+=1000000
                full=s.estimate(seq,tuple(map(tuple,pairs)),trial)
                response_changed=full[0]!=true
                need(response_changed==(k in used),'position support')
                single+=1;affected+=response_changed
                if full[2]==0 and response_changed:hidden+=1
                if not response_changed:continue
                # Removing the known bad timing recovers all differences.
                trial[k]=None
                clean=tuple(tuple(p) for p in pairs if k not in p)
                need(s.estimate(seq,clean,trial)[0]==true,'response removal')
                missing+=1
        # Every position pair gets a separate 1 ms spike with independent
        # integer jitter applied to all observations within the stated bound.
        for k,m in pairs:
            test=[v+((17*j+3)%23)-11 for j,v in enumerate(values)];test[k]+=1000000
            result=s.analyze(seq,test,g,d,h,11)
            for item,e in zip(result['estimates'],true):
                lo,hi=map(F,item['conditional_ns'])
                need(lo<=e<=hi,'bounded contamination')
                bounded+=1
        # At the first unsupported loss depth, at least one exact rank defect.
        limit=1 if h else 3
        witness=next(x for x in combinations(range(len(pairs)),limit+1)
            if r.rank(r.reduce(seq,[v for i,v in enumerate(pairs) if i not in x]))<5)
        censored=values[:]
        for t in witness:censored[pairs[t][0]]=None
        need(not s.analyze(seq,censored,g,d,h,0)['identified'],'rank failure')
        # Unknown single spike plus one marked missing response. Continuous
        # records retain all treatment contrasts after excluding both pairs.
        damaged=values[:];damaged[pairs[0][0]]=None;damaged[pairs[1][1]]+=1000000
        z=s.analyze(seq,damaged,g,d,h,0)
        if h:
            need(z['identified'] and z['singular_if_also_dropped'] and
                 all(t['conditional_ns'] is None for t in z['estimates']),'do not overpromise')
        else:
            need(z['perfect_after_exclusion']==[pairs[1]] and not z['singular_if_also_dropped'],'perfect model check')
    need((single,affected,hidden,missing,bounded)==(432,192,0,192,1440),'fixture counts')
    # A treatment-dependent slowdown is indistinguishable from a true
    # treatment contrast under this model. Never turn this into a pass.
    need(report['throughput'] is report['decision'] is None,'offline only')
    print('OK',single,'spike checks,',affected,'with nonzero influence,',hidden,
          'undetectable in the exact model,',bounded,'conditional bounds,',nbad,'bad inputs rejected')
if __name__=='__main__':main()
