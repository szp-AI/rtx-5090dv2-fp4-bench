"""Boundary and aggregate counterexamples. Synthetic integer times only."""
from pathlib import Path
import sys,json,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from timing_window import need,timing,phase,gap
def batch(x,len_ns,e):
    return dict(include_start=x,begin_ns=x+1,end_ns=x+1+len_ns,
                checked_ns=x+2+len_ns,wall_ns=len_ns,event_ns=e)
def control():
    n=90016
    rows=[batch(i*20_000_000,19_999_998,30_000_000) for i in range(n)]
    z=timing(rows)
    need(z['event_ns']==2700480000000 and z['wall_ns']<1800381000000 and
        z['over']==[n]*4 and all(z['sum_over']),'single-stream contradiction')
    del rows
    def samples(offset):
        return [dict(start_ns=1000000,e0_ns=1500000,e1_ns=2000000,sample_ns=2500000),
             dict(start_ns=901000000,e0_ns=901000000+offset,e1_ns=902000000+offset,
             sample_ns=902100000+offset)]
    delayed=gap(samples(149000000),5000000,800000000)
    need(delayed['max_entry_gap_ns']==900000000 and delayed['max_lower_ns']==1048000000 and
         delayed['one_second']=='exceeded','entry gap')
    count=0
    for offset in (0,99499999,99500000,99500001,101000000,101000001,149000000):
        for bias in (-2,0,1,999,1000,1001,99999,100000,100001,999999,1000000,1000001):
            b=[batch(6000000+j*110000000,100000000,100000000+bias) for j in range(6)]
            d=dict(rows=b,samples=samples(offset))
            w=phase(d,1)
            need(w['active']['over']==[5*int(bias>t) for t in [0,1000,100000,1000000]],'timer')
            expect='covered' if offset<=99500000 else ('uncertain' if offset<=101000000 else 'exceeded')
            need(w['energy']['one_second']==expect,'gap')
            if sys.argv[1:]==['--node']:print(json.dumps([d,1,w],separators=(',',':')))
            count+=1
    wrong=0
    for key in ('begin_ns','end_ns','include_start','checked_ns','event_ns','wall_ns'):
        y=copy.deepcopy(d);y['rows'][2][key]=False
        try:phase(y,1)
        except ValueError:wrong+=1
    for key in ('start_ns','e0_ns','e1_ns','sample_ns'):
        y=copy.deepcopy(d);y['samples'][0][key]=-5
        try:phase(y,1)
        except ValueError:wrong+=1
    need(wrong==10 and count==84,'control count')
    if len(sys.argv)==1:print(json.dumps(dict(synthetic=True,stream_events=n,clocks=count,rejected=wrong)))
if __name__=='__main__':control()
