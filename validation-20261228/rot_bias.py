"""Exact cutoff of a synthetic prior-probe delay. This does not model the GPU."""
from pathlib import Path
import sys
from fractions import Fraction
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import rot_weights as w
from stream_protocol import need,encode,read
BASE=124000000
def doc():
    seq=w.cell_schedule()
    q=read(w.FILE)
    need(q==w.build(),'holdout checks')
    plain=[dict(den=12,weights=[2 if v[3]=='pick' else 1 for v in seq[84*i:84*(i+1)] if v[0]=='probe'])
           for i in range(12)]
    coeff={name:w.breakdown(seq,cells)for name,cells in dict(raw=plain,**q['plans']).items()}
    out={}
    for lags in [(7,),(8,),(12,),(16,),(8,16)]:
        hit=[sum(i>=x and seq[i-x][3]=='pick'for x in lags)for i in range(len(seq))]
        result={}
        for name,groups in coeff.items():
            levels=[]
            for side in range(2):
                dose=[sum(c*hit[p]for group in groups[side]for p,c,b in group if b==arm)/6 for arm in (False,True)]
                x=100000*dose[0]-102244*dose[1]
                first=2244*BASE//x+1 if x>0 else None
                if first is not None:
                    for inc in [first-1,first]:
                        compare=w.project(seq,groups,[BASE+inc*g for g in hit])[side]
                        need(compare['relative']==(inc==first),'one ns step')
                levels.append(first)
            demo=w.project(seq,groups,[BASE+7000000*g for g in hit])
            result[name]=dict(first_ns=levels,example_ppm_floor=[q['gain_ppm_floor'] for q in demo])
        cuts=[v for row in result.values()for v in row['first_ns']]
        out['+'.join(map(str,lags))]=dict(by_axis=result,all_ns=max(cuts)if None not in cuts else None)
    return dict(schema='synthetic-prior-1',base_ns=BASE,example_extra_ns=7000000,patterns=out,observation=None)
if __name__=='__main__':
    x=doc();f=HERE/'rot_bias.json'
    if sys.argv[1:]==['--freeze']:
        with f.open('xb')as fp:fp.write(encode(x))
    need(f.read_bytes()==encode(x),'prior dose')
    for key,group in x['patterns'].items():print(key,group['all_ns'],group['by_axis']['raw'])
