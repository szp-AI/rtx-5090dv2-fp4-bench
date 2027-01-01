"""Replay original checked-batch times in the confirmation order. No GPU."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import rot_order as order,fp_margin as old
from stream_protocol import NS,need,encode
def limits(mode):
    s=list(order.samples(mode,'pick'));n=len(s)
    positions=[(0,n-1,161),(0,n,163)]+[(k,min(k+512,n),100)for k in range(0,n,512)]
    def index(i,w):return sum(j>0 and x==w for _,j,_,_,x in s[:i])
    table=[]
    for i,j,h in positions:
        table.append(dict(first=i,stop=j,cap_s=h,short=sum(t[1]==0 for t in s[i:j]),
            single=[index(i,1),index(j,1)],quad=[index(i,4),index(j,4)],
            changed=sum(n for _,k,_,label,n in s[i:j]if label=='pick'and k>0)))
    return table
def compute(path):
    archives={i:old.source(path,i)for i in old.HASH}
    out={'device':None,'plans':{}}
    for mode in order.MODE:
        bounds=limits(mode)
        stats={f'{m}-{n}':old.assess(bounds,archives[m],archives[n])for m in (67,69) for n in (72,78)}
        out['plans'][mode]=dict(bounds=bounds,pairs=stats)
    return out
if __name__=='__main__':
    q=compute(Path(sys.argv[1]))
    data=encode(q)
    f=HERE/'rot_margin.json'
    if sys.argv[2:]==['--freeze']:
        with f.open('xb')as fp:fp.write(data)
    need(f.read_bytes()==data,'historical replay')
    for k,g in q['plans'].items():
        cases=g['pairs'].values()
        print(k,sum(v['cases']for v in cases),
              min(v['delay_ns'][1][0]for v in cases),max(v['delay_ns'][1][1]for v in cases),
              list(map(sum,zip(*(v['with_3s']for v in cases)))))
