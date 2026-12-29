"""Power limit, endpoint energy and 1 Hz power estimates over the same interval.
Diagnostics only. Does not change any timing, safety or success rule.
"""
from pathlib import Path
import argparse,json,sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import NS,read,save,need,sha,encode,number,cut
from duration_profile import energy_brackets
from watt_cross import readings
GROUPS=[('K780','k_trial/k780-record'),('order','korder_trial/samples'),
        ('rows','extra_trial/samples'),('transfer','transfer_trial/run')]+[
        (f'{key}.{name}',f'{key}_trial/{name}') for key,items in [
        ('fp',['screen','r61','eight','scale']),
        ('twelve',['screen','placebo','twelve','original'])] for name in items]
FORMAT='fixed-meter-range-1'
def summary(slots,ends):
    n=len(slots)
    need(len(ends)==n+1 and n>=1,'whole seconds')
    e=[ends[-1][0]-ends[0][1],ends[-1][1]-ends[0][0]]
    vals=[sum(v[i] for v in slots) for i in range(3)]
    # One mW for one second is one mJ.
    return dict(seconds=n,energy=e,integral=vals,count=sum(v[3] for v in slots))
def get(d):
    need(d['complete'] is True and 'exception_type' not in d,'complete run')
    data=d['samples']
    need(len(data)>=15 and all(v['limit']==v['enforced']==400 and v['C']<63
         and not v['flags']&232 and v['start_ns']<=v['e0_ns']<=v['e1_ns']<v['sample_ns']
         for v in data),'guard')
    start=data[12]['sample_ns'];end=data[-2]['start_ns']
    n=(end-start)//NS
    need(10<=n<=2200,'window')
    q=readings(data,start,n)
    bounds=energy_brackets(data,[start+i*NS for i in range(n+1)])
    return dict(full=summary(q,bounds),settled=summary(q[2:],bounds[2:]),
       samples=len(data),limit_W=400,peak_C=max(v['C'] for v in data),
       max_gap_ns=max(y['sample_ns']-x['start_ns'] for x,y in zip(data[12:-2],data[13:-1])),
       complete_60s=max(0,n-61),above_400_lower=sum(bounds[k+60][0]-bounds[k][1]>24000000 for k in range(2,n-59)),
       above_400_upper=sum(bounds[k+60][1]-bounds[k][0]>24000000 for k in range(2,n-59)))
def describe(d):
    rows=[]
    need(d['format']==FORMAT and d['power_cap_W']==400 and d['cases'],'format')
    names=[k for k,f in GROUPS]
    need(set(d['cases'])<=set(names),'scope')
    for k in names:
        if k not in d['cases']:continue
        x=d['cases'][k]
        need(x['limit_W']==400 and number(x['peak_C']) and x['peak_C']<63 and
           number(x['max_gap_ns']) and x['max_gap_ns']>0 and
           number(x['samples']) and x['samples']>15 and len(x['artifact'])==64,'device')
        need(x['settled']['seconds']==x['full']['seconds']-2 and
            x['full']['seconds']>=10 and x['complete_60s']==max(0,x['full']['seconds']-61) and
            0<=x['above_400_lower']<=x['above_400_upper']<=x['complete_60s'],'exposure')
        out=dict(test=k,maximum_C=x['peak_C'],limit_W=x['limit_W'],above_range=[
              x['above_400_lower'],x['above_400_upper']],windows=x['complete_60s'])
        for name in ['full','settled']:
            a=x[name];n=a['seconds']
            lo,hi=a['energy'];small,mid,big=a['integral']
            need(all(number(v) for v in (lo,hi,small,mid,big,n,a['count'])) and
                0<lo<=hi and 0<small<=mid<=big and n<=a['count']<=x['samples'],'readings')
            def close(u,v):
                return bool(max(abs(u-hi)*20-hi,abs(v-lo)*20-lo)<=0)
            out[name]=dict(seconds=n,energy_W=[lo/(1000*n),hi/(1000*n)],power_W=mid/(1000*n),
                midpoint_5pct=close(mid,mid),all_choices_5pct=close(small,big),
                over=lo>400000*n,below=hi<=400000*n)
        rows.append(out)
    return rows
def build(folder):
    cases={}
    for tag,stem in GROUPS:
        p=folder/(stem+'.json.gz')
        if p.exists():
            q=read(p)
            cases[tag]=dict(artifact=sha(cut(p)),**get(q))
    doc=dict(format=FORMAT,power_cap_W=400,cases=cases)
    describe(doc)
    return doc
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--source',type=Path)
    args=a.parse_args()
    path=root/'board_windows.json'
    if args.source:
        v=build(args.source)
        if not path.exists():save(path,v,False)
        need(encode(read(path))==encode(v),'record')
    for t in describe(read(path)):
        print(t['test'],t['settled'])

