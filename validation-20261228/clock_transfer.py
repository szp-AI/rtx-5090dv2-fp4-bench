"""When a counter range has two matching ordinary timings, what can they establish?
R71 and R78 only. Durations never have performance credit on another launch.
"""
from pathlib import Path
from hashlib import sha256
from fractions import Fraction as F
from itertools import permutations
from bisect import bisect_right
import gzip,json,sys
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'capacity_ranges.py').is_file() else HERE.parent/'public'
sys.path.insert(0,str(PUB))
import capacity_ranges as cap
from stream_protocol import encode,need
DIG='287f117a0387f84a983e52d8f1ce74b092722f57f6e125f8ef6731ed3e0e42dc'
PIN='eec52e135fb663fd174217ea3d12b3acbca7a77b70f2473b0ad1665407951733'
OPS=70093866270720
G=3352
B=1000000
COSTS=(0,10000,20000,25000,30000,50000,70000,100000)
NAMES=['q0','c8x64','p16t0321u32','xv32O3']
COL=dict(zip('EATRW',cap.METRICS),B='smsp__warps_issue_stalled_barrier.sum',I='sm__issue_active.sum')
def load(folder):
    blob=(folder/'r71/capture71.json.gz').read_bytes()
    need(sha256(blob).hexdigest()==DIG,'R71 digest')
    return json.loads(gzip.decompress(blob)),cap.source(folder/'r78')
def study71(q):
    need(q['plan']==PIN and q['complete'] is True and q['seen'] is True,'R71 plan')
    need(len(q['groups'])==36 and len(q['rows'])==1740,'R71 length')
    prev=0
    for r in q['rows']:
        need(r['boundaries'] is True and r['words']==4177920 and r['errors']==0,'output')
        a,b,h,j,e=[r[k]for k in ('include_start','begin_ns','end_ns','checked_ns','event_ns')]
        need(all(type(x)is int for x in (a,b,h,j,e,r['wall_ns'])) and
             prev<a<=b<h<j and h-b==r['wall_ns'] and 0<e<1200000000,'timing')
        prev=j
    result=[]
    for i,tail in enumerate(permutations(NAMES[1:])):
        ring=[NAMES[0],*tail]
        seq=[v for k in range(4) for v in ring[k:]+ring[:k]]
        for turn,j in enumerate([0,1,5,2,4,3]):
            g=i*6+turn
            mode=['','E','EAT','EATRW','EATRB','EATRI'][(i+j)%6]
            rec=q['groups'][g]
            if mode:
                need(rec['manual'] is True and rec['dropped']==0 and rec['passes']==1 and
                     rec['metrics']==[COL[x]for x in mode] and
                     all(len(rec[k])==16 for k in ('planned','event_ns','raw')),'one pass')
                table={v['name']:v['counters'] for v in rec['raw']}
                need(len(table)==16,'duplicate')
            else:need(rec is None,'off')
            for slot,tag in enumerate(seq):
                trio=[q['rows'][12+48*g+slot+16*z] for z in range(3)]
                for z,r in enumerate(trio):
                    phase='profiled' if mode and z==1 else 'plain'
                    need((r['phase'],r['slot'],r['tag'],r['index'])==(phase,slot,tag,i+3),'slot')
                if mode:
                    label=f'x{slot:02d}_{tag}_{i+3}_{slot}'
                    need(rec['planned'][slot]==label and rec['event_ns'][slot]==trio[1]['event_ns'],'clock label')
                    v=table[label]
                    need(len(v)==len(mode) and all(type(t)in(int,float) and 0<=t<2**53 and
                        (t==int(t) or key=='I' and 2*t==int(2*t))
                        for key,t in zip(mode,v)),'count')
                    a={k:int(t)for k,t in zip(mode,v)if k in 'EAT'}
                    need(a['E']>0 and (mode=='E'or 0<a['A']<=a['E'] and a['T']*32768==OPS),'EAT')
                    result.append(dict(archive=71,tag=tag,trio=trio,**a))
    return result
def study78(q):
    plain,profiles=cap.decode(q)
    lookup={(r['pair'],r['slot'],r['off'],r['side']):r for r in plain+profiles}
    need(len(lookup)==2304,'R78 duplicates')
    table=[];off=[]
    for r in profiles:
        def triple(flag):
            out=[lookup[r['pair'],r['slot'],flag,z]for z in range(3)]
            need(all((s['tag'],s['index'])==(r['tag'],r['index'])for s in out),'same position')
            return out
        table.append(dict(archive=78,tag=r['tag'],E=r['E'],A=r['A'],T=r['T'],trio=triple(False)))
        if r['tag']=='half':off.append(triple(True))
    return table,off
def codes(rows,k,profile):
    counts=[0]*8
    for trio in rows:
        idx=0
        for j,row in enumerate(trio):
            cutoff=35000000 if profile and j==1 else 33000000
            need(row[k]!=cutoff,'no ties at split')
            idx=2*idx+int(row[k]>cutoff)
        counts[idx]+=1
    need(sum(counts)==96,'capacity groups')
    return dict(patterns=counts,agree=sum(counts[i]for i in (0,2,5,7)),
                opposite=counts[2]+counts[5])
def duration(record,k,rule):
    x,y,z=[r[k]for r in record['trio']]
    if rule=='center':return y
    if rule=='mean':return F(x+z,2)
    if rule=='near':return min(x,z)
    if rule=='both':return max(x,z)
    if rule=='compatible':
        # Keep center if neither unprofiled side is in the same latency class.
        return min([y]+[t for t in (x,z)if record['tag']!='half'or (y>35000000)==(t>33000000)])
    raise ValueError('duration rule')
def ceiling(x):
    return -(-x.numerator//x.denominator)
def summary(data,k,rule):
    # x: thousands of logical operations per active cycle. y: total elapsed cycles per ns.
    denoms=sorted(z['A']for z in data if 'A'in z)
    supply=[F(z['E'],duration(z,k,rule))for z in data]
    best=max(supply)
    high=F(OPS,1000*denoms[0])*best
    # At tolerance p per million, allow A to decrease by p and E to
    # increase by p, then take the two most favorable factors independently.
    crosses=[]
    for p in COSTS:
        n=0
        for rate in supply:
            threshold=(OPS*rate*(B+p))//(G*1000*(B-p))
            n+=bisect_right(denoms,threshold)
        crosses.append(n)
    x0=max(F(z['E'],z['trio'][1][k])for z in data)
    over=[i for i,v in enumerate(supply)if v>x0]
    label=lambda z:str(z['archive'])+'-'+z['tag']
    return dict(floor_milli_TOPS=int(1000*high),upper_milli_TOPS=ceiling(1000*high),
        first_possible_ppm=max(0,ceiling(B*(G-high)/(G+high))),
        supplying=sorted({label(z)for z,v in zip(data,supply)if v==best}),
        work=sorted({label(z)for z in data if z.get('A')==denoms[0]}),
        over_center=len(over),over_slow_to_fast=sum(
            data[i]['tag']=='half' and data[i]['trio'][1][k]>35000000 and
            min(r[k]for r in data[i]['trio'][::2])<33000000 for i in over),
        pairs=len(supply)*len(denoms),possible=crosses)
def cross_check(data,ppm):
    # Compare all four slots per tag within one profiled 16-slot group.
    # These are measured pairs with instrumentation, not ordinary counters.
    pairs=[]
    for i in range(0,len(data),16):
        chunk=data[i:i+16]
        if 'A'not in chunk[0]:continue
        for t in set(r['tag']for r in chunk):
            cells=[r for r in chunk if r['tag']==t]
            need(len(cells)==4 and len({r['trio'][1]['index'] for r in cells})==1,'matched slots')
            pairs.extend(permutations(cells,2))
    need(len(pairs)==2304,'directed pairs')
    def count(sub):
        left=right=either=joint=0
        for a,b in sub:
            x=b['A']*B<a['A']*(B-ppm)
            y=b['E']*B>a['E']*(B+ppm)
            left+=x;right+=y;either+=x or y;joint+=x and y
        return [len(sub),left,right,either,joint]
    return dict(tolerance_ppm=ppm,all=count(pairs),r71=count([v for v in pairs if v[0]['archive']==71]),
                half=count([v for v in pairs if v[0]['tag']=='half']),
                rest=count([v for v in pairs if v[0]['archive']==78 and v[0]['tag']!='half']))
def analysis(d71,d78):
    r71=study71(d71);r78,off=study78(d78)
    allrows=r71+r78
    need(len(allrows)==864 and sum('A'in z for z in allrows)==768,'joint samples')
    meta=dict(schema='clock-transfer-1',captures={'71':DIG,'78':cap.ID},tolerance_ppm=COSTS,
          ordinary_analogs=1728,elapsed=864,common=768,goal=G,clocks={},gpu_result=None)
    for k in ('event_ns','wall_ns'):
        s={'on':codes([v['trio']for v in r78 if v['tag']=='half'],k,True),'off':codes(off,k,False)}
        for tag,group in [('pooled',allrows),('R71',r71),('R78',r78),
                         ('same_image_78',[v for v in r78 if v['tag']!='q0']),
                         ('q0',[v for v in allrows if v['tag']=='q0']),
                         ('level_only',[v for v in r78 if v['tag']=='level']),
                         ('half_only',[v for v in r78 if v['tag']=='half'])]:
            s[tag]={rule:summary(group,k,rule)for rule in ('center','mean','near','both','compatible')}
        s['repeat']={key:cross_check(allrows,s['pooled'][key]['first_possible_ppm'])
                     for key in ('near','compatible')}
        meta['clocks'][k]=s
    return meta
if __name__=='__main__':
    need(sys.argv[2:]in ([],['--freeze']),'mode')
    result=analysis(*load(Path(sys.argv[1])))
    file=HERE/'clock_transfer.json'
    if sys.argv[2:]:
        with file.open('xb')as f:f.write(encode(result))
    need(encode(result)==file.read_bytes(),'clock transfer replay')
    for k,stats in result['clocks'].items():
        print(k,stats['on'],stats['off'])
        for rule,q in stats['pooled'].items():
            print(rule,q['upper_milli_TOPS'],q['first_possible_ppm'],q['over_center'],q['over_slow_to_fast'],q['possible'])
