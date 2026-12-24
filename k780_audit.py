"""Recompute counts and throughputs from the public JSON. Python 3.10+, CPU only."""
from pathlib import Path
from statistics import median
from collections import Counter
import json,sys,math

def ok(c):
    if not c: raise ValueError('inconsistent data')

def near(x,y,tol=.001):
    ok(math.isclose(x,y,abs_tol=tol,rel_tol=1e-7))

def ops_of(name,sms):
    mode,ch,bpsm=name.split('-')
    return 1536*32*4*sms*int(bpsm[:-1])*{'u8mix':8192,'u8':8192,'fp4':16384,'fp4sp':32768}[mode]

def means(h):
    win=h['windows']
    ops=h['per_launch_ops']*sum(x['launches'] for x in win)
    return ops/(1e9*sum(x['event_ms'] for x in win)),ops/(1e12*sum(x['elapsed'] for x in win))

def audit(m):
    stats=m['stats']
    print(len(stats),'profiles')
    ok([x['K'] for x in m['verification']]==[8192,16384,32768,65536])
    for v in m['verification']:
        ok(v['profiles']==len(stats) and v['range_ok'] and v['stop_ok'] and v['all_words']==16384 and v['cpu_words']==512)
    for v in stats.values():
        ok(v['active']*v['nt']//32==v['warps'])
        ok(v['active']*(v['smem']+m['reserved_per_CTA'])<=m['smem_per_SM'])
        ok(v['active']*v['nt']*v['regs']<=m['reg_per_SM'])
    a=m.get('matrix',{})
    if a:
        op=a['per_launch_ops']
        ok(op==2*a['M']*a['N']*a['K']==2*a['tiles']*160*256*a['K'])
    for h in m.get('holds',[]):
        name=h['label']
        exp=op if name in stats else ops_of(name,m['SMs'])
        ok(exp==h['per_launch_ops'])
        t=0.
        rows=h['windows']
        for x in rows:
            t+=x['elapsed']
            near(t,x['t'])
            ok(x['limit']==400 and x['C']<70 and x['launches']>0)
            near(x['event_T'],x['launches']*exp/(x['event_ms']*1e9))
            near(x['wall_T'],x['launches']*exp/(x['elapsed']*1e12),.02)
        ev,wall=means(h)
        print(name,'s,event_T,wall_T',*[round(k,3) for k in (t,ev,wall)],'median MHz,W and max C',
              median(r['clock'] for r in rows),median(r['W'] for r in rows),max(r['C'] for r in rows),
              'reasons',dict(Counter(r['reasons'] for r in rows)))
    for l,r in [('controls',m.get('controls',[])),*m.get('trials',{}).items()]:
        if not r: continue
        profiles=set(x[1] for x in r)
        if l=='greedy':ok(profiles==set(stats))
        if l=='controls':ok(profiles==set(m['probe_checks']))
        ok(len(r)==len({(x[0],x[1]) for x in r})==len(profiles)*len(set(x[0] for x in r)))
        for i,name,ms,speed,_,_ in r:
            o=op if name in stats else 6*ops_of(name,m['SMs'])
            near(speed,o/(ms*1e9))
        print(l,'median event TOPS')
        top=sorted(((median(x[3] for x in r if x[1]==n),n) for n in profiles),reverse=True)
        for i,(rate,name) in enumerate(top):
            print(i+1,name,round(rate,3))

def scale(obj):
    rows=obj['rows']
    valid=[]
    for r in rows:
        nt=r['nt']
        mode=r['mode']
        ops=32*(nt//32)*(16384*64 if mode=='ffma' else 4096*(8192 if mode=='u8mix' else 32768))
        ok(r['ops_block']==ops and r['limit']==400)
        n=r['blocks']
        a=r['timing']
        ok(len(a)==n and min(v[0] for v in a)==0)
        ok(len(set(x[3] for x in a))==r['distinct'] and sum(x[3]!=x[4] for x in a)==r['moved'])
        ok(min(x[1] for x in a)-max(x[0] for x in a)==r['common_ns'])
        near(r['event_T'],n*ops/(1e9*r['ms']))
        near(r['span_T'],n*ops/(1000*max(x[1] for x in a)))
        near(r['SM_ops_per_cycle'],ops/median(x[2] for x in a))
        near(r['clock_from_timers_MHz'],median(1000*x[2]/(x[1]-x[0]) for x in a))
        if n==r['distinct'] and not r['moved'] and r['common_ns']>0:valid.append(r)
    print('retained',len(valid),'of',len(rows))
    for key in sorted({(x['mode'],x['nt'],x['blocks']) for x in rows}):
        group=[x for x in valid if (x['mode'],x['nt'],x['blocks'])==key]
        print(*key,len(group),*[round(median(y[q] for y in group),3)
              for q in ['event_T','span_T','SM_ops_per_cycle','clock_from_timers_MHz']] if group else [])
def confirm(m):
    groups={}
    for seed,r in m['seeds'].items():
        check=set()
        for rep,k,ms,rate,clk,w in r:
            ok((rep,k) not in check and 0<=rep<m['repetitions'])
            check.add((rep,k))
            near(rate,m['tiles']*160*256*m['k']*2*m['launches']/(ms*1e9))
            groups.setdefault(k,{}).setdefault(seed,[]).append(rate)
    for k,sets in groups.items():
        ok(len(sets)==len(m['seeds']) and all(len(a)==m['repetitions'] for a in sets.values()))
        mid=[median(a) for a in sets.values()]
        print(k,'median of medians',round(median(mid),3),'per seed',*[round(x,3) for x in mid])

def steps(m):
    groups={}
    for h in m['series']:
        mode=h['mode']
        n=h['blocks']
        per=(16384*64 if mode=='ffma' else 4096*(8192 if mode=='u8mix' else 32768))*32*(m['nt']//32)*n
        ok(h['per_launch_ops']==per)
        for x in h['windows']:
            near(x['event_T'],x['launches']*per/(x['event_ms']*1e9))
            near(x['wall_T'],x['launches']*per/(x['elapsed']*1e12),.02)
            ok(x['limit']==400 and x['C']<70)
        groups.setdefault((mode,n),[]).append(means(h)[0])
    for key,a in sorted(groups.items()):
        ok(len(a)==2)
        print(*key,round(sum(a)/2,3),*[round(x,3) for x in a])
def duty(m):
    ok(len(m['sequences'])==8)
    for v in m['sequences']:
        ops=ops_of(v['label'],170)
        ok(ops==v['single_ops'] and v['before']['limit']==v['after']['limit']==400)
        near(v['event_T'],v['launches']*ops/(1e9*v['total_ms']))
        near(v['wall_T'],v['launches']*ops/(1e12*v['elapsed']))
        for t,ms,ev in v['samples']:
            near(ev,ops/(1e9*ms))
        print(v['label'],v['requested_gap'],v['launches'],round(v['event_T'],3),round(v['wall_T'],3))

if __name__=='__main__':
    for f in sys.argv[1:]:
        m=json.loads(Path(f).read_text(encoding='ascii'))
        if 'stats' in m:audit(m)
        elif 'timing_columns' in m:scale(m)
        elif 'seeds' in m:confirm(m)
        elif 'series' in m:steps(m)
        elif 'sequences' in m:duty(m)
        else:raise ValueError('unknown file')
