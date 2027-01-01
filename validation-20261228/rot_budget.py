"""How much per-return CPU work fits in a replay of old q0 batch costs?
Includes all layout and control jobs. No claim about the actual GPU duration.
"""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'fp_margin.py').is_file()else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(PUB)]
import fp_margin as old,rot_margin as held,rot_order as design
from stream_protocol import NS,need,encode
RESERVE=3*NS
def estimate(bounds,x,y):
    bank=[]
    for b in bounds:
        full=old.rolling(x[0],b['quad'])
        single=old.rolling(y[0],b['single'])
        rest=b['cap_s']*NS-RESERVE-b['short']*y[1]
        jobs=b['short']+4*(b['quad'][1]-b['quad'][0])+b['single'][1]-b['single'][0]
        bank.append((full,single,rest,jobs,b['changed']))
    stats=[]
    for delay in (0,4000000):
        values=[];tight=[0]*len(bank)
        for i in range(len(x[0])):
            for j in range(len(y[0])):
                margin,index=min(((cap-a[i]-b[j]-n*delay-1)//all_jobs,m)
                    for m,(a,b,cap,all_jobs,n)in enumerate(bank))
                values.append(margin);tight[index]+=1
        stats.append(dict(candidate_extra_ns=delay,cases=len(values),ns_per_return=[min(values),max(values)],
                    fit=[sum(b>=k*1000000 for b in values)for k in range(7)],first_limit=tight))
    return stats
def compute(root):
    records={k:old.source(root,k)for k in old.HASH}
    report=dict(schema='return-budget-1',reserve_ns=RESERVE,simulation=True,hardware=None,plans={})
    for mode in design.MODE:
        b=held.limits(mode)
        data={f'{m}-{n}':estimate(b,records[m],records[n])for m in (67,69)for n in (72,78)}
        report['plans'][mode]=data
    return report
def ranges(d):
    for mode,cases in d['plans'].items():
        for i in range(2):
            q=[k[i]for k in cases.values()]
            yield [mode,q[0]['candidate_extra_ns'],min(x['ns_per_return'][0]for x in q),
                 max(x['ns_per_return'][1]for x in q),list(map(sum,zip(*(x['fit']for x in q))))]
if __name__=='__main__':
    data=compute(Path(sys.argv[1]))
    f=HERE/'rot_budget.json'
    if sys.argv[2:]==['--freeze']:
        with f.open('xb')as fp:fp.write(encode(data))
    need(f.read_bytes()==encode(data),'return budget')
    for r in ranges(data):print(*r)
