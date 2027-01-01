"""Deterministic synthetic data for the scoring function only. No event or GPU metadata."""
from pathlib import Path
import sys,random
sys.path.insert(0,str(Path(__file__).resolve().parent))
import judge143 as j,plan143 as p
from plan143 import need,enc
def case(k,seed,mode):
    randoms=random.Random(seed)
    rows=[];bits=[]
    def append(item,override=None):
        phase,i,tag=item
        first=tag=='P/'+k
        dt=112000000 if first else 125000000
        if mode=='rate':dt+=10000000
        if mode=='tie' and phase=='qualify':dt=120000000
        if mode=='baseline' and tag=='Q':dt=111000000
        if mode in ('one bad','two bad') and i in ([5] if mode=='one bad' else [4,5]) and first:
            dt=124000000
        if override is not None:dt=override
        if mode not in ('tie','63','64'):dt+=randoms.randrange(0,350001)
        rows.append([*item,dt,dt-25111,dt-39222])
    for item in p.initial():append(item)
    name=j.shortlist(rows)[0]
    need(name==(p.HIGH[0] if mode=='tie' else k),'nomination')
    for item in p.fixed(name):append(item)
    visits={}
    for n,(i,t,parallel) in enumerate(p.votes(name)):
        v=visits.get((i,t),0)
        visits[i,t]=v+1
        bit=v%2 if mode in ('63','64') else randoms.getrandbits(1)
        if mode=='empty' and i==4 and t=='Q':bit=0
        if v==15 and mode not in ('63','64','empty'):
            past=[b for b,pat in zip(bits,p.votes(name)) if pat[:2]==(i,t)]
            if len(set(past))==1:bit=1-past[0]
        bits.append(bit)
        switch=None
        if mode in ('63','64') and n//3>=int(mode):
            switch=118500001 if bit else 118499999
        append(p.choose((i,t,parallel),bit),switch)
    return rows,bits
def reject(fn):
    try:fn()
    except ValueError:return 1
    raise AssertionError('expected rejection')
def faults(data,bits):
    n=0
    def mutate(arr,h,bad):
        nonlocal n
        old=arr[h]
        try:
            arr[h]=bad
            n+=reject(lambda:j.evaluate(data,bits,True))
        finally:arr[h]=old
    for row in data:mutate(row,2,'invalid')
    for i in range(len(bits)):mutate(bits,i,1-bits[i])
    for i in (0,9,10,29,30,129,130,321,322,609):
        for index,value in ((0,''),(1,True),(3,False),(3,1),(4,0),(5,1.5),(5,1200000000)):
            mutate(data[i],index,value)
    n+=reject(lambda:j.evaluate(data[:-1],bits,True))
    n+=reject(lambda:j.evaluate(data,bits[:-1],True))
    n+=reject(lambda:j.evaluate(data,bits,1))
    need(n==971 and j.evaluate(data,bits,True)['eligible'],'fault count and restoration')
    return n
def exact():
    u=j.F(p.K*10,23117824)
    need(not j.enough(u,2*u) and j.enough(u-1,2*u),'rate strict')
    v=j.F(100000000)
    w=v*102244/100000
    need(not j.enough(v,w) and j.enough(v,w+1),'ratio strict')
def main(pipe):
    p.verify();exact()
    n=cases=0
    for k in p.HIGH:
        for mode in ('pass','baseline','empty','rate','off','tie','63','64','one bad','two bad'):
            data,bits=case(k,811+cases,mode)
            ok=mode!='off'
            report=j.evaluate(data,bits,ok)
            expect=mode in ('pass','64','one bad') or mode=='tie' and k==p.HIGH[0]
            need(report['eligible'] is expect and report['duration_result'] is None,'outcome '+str((k,mode,report['eligible'])))
            if mode in ('63','64'):
                need(all(v['votes']==[int(mode)]*3 for v in report['comparisons'].values()),'vote boundary')
            if not cases:n=faults(data,bits)
            cases+=1
            if pipe:print(enc(['synthetic timing',data,bits,ok,report]).decode())
    if pipe:print(enc(['checked',cases,n]).decode())
    else:print('Synthetic scoring scenarios',cases,'rejected',n,'no measurement')
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe']),'mode')
    main(len(sys.argv)==2)
