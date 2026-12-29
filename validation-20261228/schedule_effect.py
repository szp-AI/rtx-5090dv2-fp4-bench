"""Bound the scale of a proposed fixed-batch scheduling change in R75.
These same-input, best-of-repeats calculations are deliberately optimistic.
Only the unmodified totals are measurements. There is no duration verdict.
"""
from pathlib import Path
import json,gzip,hashlib,argparse,sys
from collections import Counter,defaultdict
from fractions import Fraction
ROOT=Path(__file__).resolve().parent
SOURCE='820b8792484156726399c938911d33f6de54924b1c120462461ead4588cc90ad'
REPORT='cce986b487deee053af3be0ae3570d2f026556a7efa3f11d431fb7506483021e'
LOGICAL=70093866270720*4
SLOW=127000000
PRIMARY=['q0','aa']
STANDARD='u2 s2 p2 u4 s4'.split()
TIMERS='t2 b2 d2 t4 b4'.split()
LABELS=PRIMARY+STANDARD+TIMERS
COLUMNS='wall_sum event_sum slow_count slow_sum fastest_wall fastest_event'.split()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def load(f,h):
    data=Path(f).read_bytes()
    need(hashlib.sha256(data).hexdigest()==h,'R75 digest')
    return json.loads(gzip.decompress(data) if data[:2]==b'\x1f\x8b' else data)
def one(batch):
    t=[r['wall_ns'] for r in batch];ev=[r['event_ns'] for r in batch]
    over=[x for x in t if x>SLOW]
    return [sum(t),sum(ev),len(over),sum(over),min(t),min(ev)]
CATALOG='df711628df9d7c7f1ec72efdc919fb50e7ce54d39b02e8b39a96e15af8ad4417'
def extract(folder):
    import base64
    folder=Path(folder)
    meta=load(folder/'catalog75.json',CATALOG)
    need(meta['sha']==SOURCE and meta['size']==20322432 and len(meta['parts'])==178,'release')
    blob=bytearray()
    for i,row in enumerate(meta['parts']):
        name='part%03d.json.gz'%i
        need(name==row['name'],'filename')
        payload=load(folder/name,row['stored'])
        need(payload['i']==i and payload['left']==len(blob),'piece order')
        b=base64.b64decode(payload['b'],validate=True)
        need(len(b)==row['size'] and hashlib.sha256(b).hexdigest()==row['sha'],'content')
        blob.extend(b)
    need(len(blob)==meta['size'] and hashlib.sha256(blob).hexdigest()==SOURCE,'archive')
    return json.loads(gzip.decompress(blob)),load(folder/'analysis75.json',REPORT)
def collect(folder):
    a,b=extract(folder)
    need(a['complete'] and a['after_release'] and a['final_check'] and a['seen'],'capture')
    need(b['source']==SOURCE and b['timing_eligible'] is True and b['energy']['consistent'] and
         b['energy']['enough_coverage'] and 0<b['gap_ns']<=10**9 and b['duration'] is None,'review')
    rows=a['rows'];p=rows[24:]
    need(len(rows)==600 and len(p)==b['scored']==576 and sum(v['launches'] for v in rows)==b['launches']==900,'scope')
    need(all(q['boundaries'] and q['errors']==0 and q['count']==4 and q['words']==4177920*4 for q in rows),'work')
    need(all(v['checked_ns']<=w['include_start'] for v,w in zip(rows,rows[1:])),'timeline')
    bins=defaultdict(list)
    for i,q in enumerate(p):
        k=q['tag'];t=q['wall_ns'];ix=q['index'];s=q['side']
        need(q['phase']=='measure' and (s,q['pos'])==divmod(i,144) and 2<=ix<=7,'order')
        need(k in LABELS and q['launches']==(4 if k in PRIMARY else 1) and bool(q['markers'])==(k in TIMERS),'tags')
        need(0<q['event_ns']<=t==q['end_ns']-q['begin_ns'] and
             q['include_start']<=q['begin_ns'] and q['end_ns']<=q['checked_ns'] and
             q['with_checks_ns']==q['checked_ns']-q['include_start'],'clocks')
        bins[k,ix].append(q)
    for i in range(0,len(p),12):
        segment=p[i:i+12]
        need(Counter(v['tag'] for v in segment)==Counter(LABELS) and len({v['index'] for v in segment})==1,'shared input')
    groups={}
    for k in LABELS:
        x=[]
        for j in range(2,8):
            z=bins[k,j]
            need(Counter(v['side'] for v in z)==Counter({s:2 for s in range(4)}),'eight matched repeats')
            x.append(one(z))
        ref=b['scores'][k]
        need([sum(v[q] for v in x) for q in range(3)]==
             [ref['wall_ns']['ns'],ref['event_ns']['ns'],ref['slow']],'original totals')
        if k in TIMERS:
            r=b['profiles'][k]
            need(r['position_known']==48 and r['slow_unbalanced']==r['unbalanced']==r['slow_known']==ref['slow'],'profile totals')
        groups[k]=x
    doc=dict(version=1,source=SOURCE,review=REPORT,logical=LOGICAL,threshold_ns=SLOW,
        columns=COLUMNS,groups=groups,fixed_duration=None)
    verify(doc)
    return doc
def validate(x):
    need(len(x)==6 and all(type(t) is int and t>=0 for t in x),'aggregate type')
    t,e,k,z,m,w=x
    need(0<w<=m<=t//8 and w*8<=e<=t and 0<=k<=8 and z<=t,'bounds')
    need((z==0 if k==0 else z>=k*(SLOW+1)) and (m>SLOW)==(k==8),'cutoff')
    need((8-k)*m<=t-z<=(8-k)*SLOW,'remaining sum')
    need((k==8 and t>=8*m) or (k<8 and t-z<=m+(7-k)*SLOW),'minimum')
def tops(t,n=48):return float(Fraction(n*LOGICAL,t*1000))
def verify(doc):
    d=doc['groups']
    need(set(d)==set(LABELS) and doc['version']==1 and doc['logical']==LOGICAL and
         doc['columns']==COLUMNS and doc['threshold_ns']==SLOW and doc['source']==SOURCE and
         doc['review']==REPORT and doc['fixed_duration'] is None,'contract')
    for v in d.values():
        need(len(v)==6,'sets')
        for c in v:validate(c)
    pair=sum(v[0] for tag in PRIMARY for v in d[tag])
    ctl=tops(pair,96)
    result={}
    for key,rows in d.items():
        t,e,k,z,m,w=map(sum,zip(*rows))
        # Every diagnosed slow observation gets the best wall time seen on
        # the same input in this arm. All other observations remain intact.
        lower=t-z+sum(n*mini for _,_,n,_,mini,_ in rows)
        need(8*m<=lower<=t,'same-input envelope')
        result[key]=dict(slow=k,measured=tops(t),event=tops(e),trimmed=tops(lower),
            fastest_all=tops(m,6),savings_ms=(t-lower)/1e6,
            trimmed_vs_controls=float(100*(Fraction(pair,2*lower)-1)),fallbacks=sum(v[2]==8 for v in rows))
    bundles={}
    for name,keys in [('uninstrumented',PRIMARY+STANDARD),('all',LABELS)]:
        bars=[min(d[k][i][4] for k in keys) for i in range(6)]
        bundle=tops(sum(bars),6)
        bundles[name]=dict(best_input=bundle,best_single=tops(min(bars),1),gain=100*(bundle/ctl-1),
           event_input=tops(sum(min(d[k][i][5] for k in keys) for i in range(6)),6))
    return dict(reference=ctl,results=result,bundles=bundles,
         tagged=sum(result[k]['slow'] for k in TIMERS),other=sum(result[k]['slow'] for k in STANDARD))
if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__);arg.add_argument('--release',type=Path)
    opt=arg.parse_args();path=ROOT/'schedule_effect.json'
    if opt.release:
        data=collect(opt.release)
        if not path.exists():
            with path.open('x',encoding='ascii') as f:f.write(json.dumps(data,separators=(',',':'),sort_keys=True)+'\n')
        need(data==json.loads(path.read_bytes()),'rebuild')
    print(json.dumps(verify(json.loads(path.read_bytes())),indent=2))

