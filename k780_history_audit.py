"""CPU-only verification. Python 3.10+ with NumPy. Uses no CUDA imports."""
from pathlib import Path
from collections import Counter
from itertools import product,permutations
import numpy as np
import json,gzip,hashlib,random

ROOT=Path(__file__).resolve().parent
MODES=('scalar','int8','fp4','h16','h32')
LONG=1600000
SHORT=320000
CUTOFF={'int8':276,'fp4':276,'scalar':300,'h32':546,'k780':200}


def need(ok,msg):
    if not ok:raise ValueError(msg)


def read(name):
    return json.loads(gzip.decompress((ROOT/('k780_'+name+'.json.gz')).read_bytes()))


def check_schedule(o,handoff=False):
    rng=random.Random(o['seed'])
    runs=iter(o['rows'])
    tests=('int8','fp4','h32')+(('scalar',) if o.get('extra') else ())
    if handoff:tests=('k780',)
    rounds=10 if handoff else o['rounds']
    need(o['negative']==[0]*5,'wrong-input controls')
    for rep in range(rounds):
        cases=list(product((SHORT,LONG),tests,MODES))
        rng.shuffle(cases)
        for duration,test,prime in cases:
            mask=[0,1]*85
            rng.shuffle(mask)
            for inv in (0,1):
                x=next(runs)
                need((x['rep'],x['delay'],x.get('test','k780'),x['prime'],x['inv'])==
                     (rep,duration,test,prime,inv),'assignment order')
                need(x['mask']==[v^inv for v in mask],'SM randomization')
                need(x['good']==43520 and 0<min(x['warm'])<=max(x['warm'])<112,'result or loop limit')
                dt=np.asarray(x['ns'])
                ticks=np.asarray(x['ticks'])
                start=np.asarray(x['start'])
                need(dt.shape==ticks.shape==(170,8 if handoff else 17),'dimensions')
                need(dt.min()>0 and ticks.min()>0 and start.shape==(170,),'timestamps')
                if handoff:
                    pre=np.asarray(x['prefix'])
                    need(pre.shape==(170,2) and pre.min()==0 and pre.max()<=start.min(),'kernel order')
                    need((pre[:,1]-pre[:,0]).min()>=duration,'warm time')
                else:
                    need(start.min()==0 and dt[:,0].min()>=duration,'prefix time')
                need((start+dt.sum(axis=1)).max()<=1e6*x.get('event_ms',x.get('ms')),'event envelope')
    need(next(runs,None) is None,'additional launches')


def detail(o,tag,delay=LONG,test='k780'):
    rows=[r for r in o['rows'] if r['prime']==tag and r.get('test','k780')==test and r['delay']==delay]
    def field(name):return np.array([r[name] for r in rows])
    mask=field('mask').astype(bool)
    sl=slice(0,4) if test=='k780' else slice(1,9)
    us=field('ns')[:,:,sl].sum(axis=2)/1000
    ghz=field('ticks')[:,:,sl].sum(axis=2)/(us*1000)
    slow=us>CUTOFF[test]
    diffs=100*((slow&mask).sum(axis=1)-(slow&~mask).sum(axis=1))/85
    per_pair=diffs.reshape(-1,2).mean(1)
    return mask,slow,us,ghz,field('start'),diffs,per_pair


def describe(o,tag,delay,test):
    m,f,us,hz,start,diff,pairs=detail(o,tag,delay,test)
    print(f'{delay//1000:4} {tag:6} {test:6}  {int((m&f).sum()):4}/{int(m.sum())} '
          f'vs {int((~m&f).sum()):4}/{int(m.sum())}  mean {diff.mean():+6.2f} pp   '
          f'pairs (+/=/-) {sum(pairs>0)}/{sum(pairs==0)}/{sum(pairs<0)}')
    if test=='k780' and delay==LONG and tag in ('int8','fp4','h16'):
        print('  maximum spread of K780 first markers (us)',np.ptp(start,axis=1).max()/1000)
        rows=[r for r in o['rows'] if r['prime']==tag and r['delay']==delay]
        gap=(start-np.asarray([r['prefix'] for r in rows])[:,:,1])/1000
        for key,ix in [('FFMA',~m),('treated, slow',m&f),('treated, normal',m&~f)]:
            print(' ',key,'median us, GHz proxy, gap us',
                  np.round([np.median(us[ix]),np.median(hz[ix]),np.median(gap[ix])],4))
        print('  median launch delta, distinct affected SMs',round(np.median(diff),3),f.any(axis=0).sum())
        for threshold in [170,200,250,300]:
            print(' ',threshold,'us',int(((us>threshold)&m).sum()),int(((us>threshold)&~m).sum()))


def rate(items,name):
    rows=[r for test in items for r in test['rows'] if r['name']==name]
    return items[0]['ops']*sum(r['n'] for r in rows)/sum(r['ms'] for r in rows)/1e9


def timing(o,label):
    items=o['tests']
    hold=items if label=='B' else items[1:]
    expected=[274111,274123,274127,274139,274147,274163,274171,274177] if label=='B' else [
              151103,151121,151133,151141,151153,151157]
    need([x['data_seed'] for x in hold]==expected,'input order')
    for item in items:
        names=item['names']
        screen=item['data_seed']==81131
        need(item['ops']==7301444403200 and len(item['reference'])==64,'work or hash')
        g=11 if screen else 3
        need(len(set(names))==len(names)==g,'candidate count')
        need(set(names)==set(o['profiles']) if screen else set(names)=={'upstream','PL30','readB_pl'},'methods')
        reps=22 if screen else 6 if label=='B' else 12
        n=2 if screen else 10 if label=='B' else 4
        rows=item['rows']
        need(len(rows)==g*reps and all(r['n']==n and 0<r['ms']<550 for r in rows),'batches')
        orders=[]
        for i in range(reps):
            order=tuple(r['name'] for r in rows if r['rep']==i)
            need(sorted(order)==sorted(names),'order')
            orders.append(order)
        for phase in zip(*orders):
            need(all(Counter(phase)[k]==reps//g for k in names),'position balance')
        if not screen:
            need(set(orders)==set(permutations(names)) and len(set(Counter(orders).values()))==1,
                 'balanced permutations')
    if label=='A':
        eligible=[k for k in items[0]['names'] if k not in ('upstream','PL30')]
        need(max(eligible,key=lambda k:rate(items[:1],k))==o['winner']=='readB_pl','selection')
        for k,m in o['profiles'].items():
            need(m['module_input_sha256']==m['compile_audit']['cubin_sha256'],'image hash')
            print('screen',k,m['regs'],m['loads'],m['stores'],round(rate(items[:1],k),3))
    print('holdout',label,'launches',sum(r['n'] for s in hold for r in s['rows']))
    for name in ('upstream','PL30','readB_pl'):
        print(name,round(rate(hold,name),5))
    for control in ('upstream','PL30'):
        deltas=[100*(rate([x],'readB_pl')/rate([x],control)-1) for x in hold]
        print('readB_pl vs',control,'pooled %',round(100*(rate(hold,'readB_pl')/rate(hold,control)-1),5),
              'by seed %',np.round(deltas,3))


def main():
    a,b,c,v=(read(x) for x in ('history','historyB','handoff','forward'))
    need(a['meta']['cubin_sha256']==b['meta']['cubin_sha256'],'kernel drift')
    need(c['image']==read('bridgeA')['profiles']['watch16']['module_input_sha256'],'watch image')
    need((a['seed'],a['rounds'],b['seed'],b['rounds'],c['seed'])==(240195,6,781729,10,781729),'plan')
    need(v['checks'].keys()=={f'{k}_{r}' for k in [8192,16384,32768,65536] for r in [0,1]},'CPU checks')
    for label,x in [('A',a),('B',b),('handoff',c),('timing',v)]:
        rows=x.get('rows',[])+[r for t in x.get('tests',[]) for r in t['rows']]
        need(all(r['limit']==400 and r['C']<70 and not r['reasons']&(8|32|64|128) for r in rows),'telemetry')
        print(label,x['gpu'],x['driver'],len(rows),'max W',max(r['W'] for r in rows))
        if x is v:continue
        check_schedule(x,x is c)
        for delay in (SHORT,LONG):
            for test in sorted({r.get('test','k780') for r in x['rows']}):
                for tag in MODES:
                    describe(x,tag,delay,test)
    for k,m in c['profiles'].items():
        need(m['module_input_sha256']==v['profiles'][k]['module_input_sha256']==
             m['compile_audit']['cubin_sha256'],'hand-off candidate binary')
    timing(v,'A')
    timing(c,'B')


if __name__=='__main__':main()
