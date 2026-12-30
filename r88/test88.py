"""Independent inverse checks for tags, physical supports and replay records."""
import json,sys,itertools
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify88 as v, support88 as s,bind88 as b
from bind88 import need, enc
def refuse(fn,*args):
    try:fn(*args)
    except ValueError:return
    raise AssertionError('unexpected success')
def groups():
    seen=set();counts=[0]*5;total=0
    for i,j in itertools.combinations(range(4),2):
        mask=i+4*j
        need(mask in b.MASKS,'mask')
        seen.add(mask)
        kept=sorted([2*i,2*i+1,2*j,2*j+1])
        p=[0,2,4,6,1,3,5,7]
        nn=[p.index(x) for x in kept]
        need(sorted(nn)==[i,j,i+4,j+4],'permuted indices')
        need([kept[h] for h in (0,2,1,3)]==[p[k] for k in sorted(nn)],'stored order')
        for half in (0,1):counts[sum(x//4==half for x in kept)]+=1
        for first in range(0,128,8):
            for r in kept:
                global_k=first+r
                changed=first+p.index(r)
                need(changed//64==global_k//64,'K64 plane')
                total+=1
    need(seen==set(b.MASKS) and counts==[2,0,8,0,2] and total==384,'support counts')
    return counts
def inverse(info):
    m=info['tag_domain']
    patterns={}
    by_b={}
    for g in info['groups']:
        a=tuple(map(abs,g['weights']))
        need(a not in by_b,'distinct B')
        by_b[a]=(g['deck'],g['half'])
        for i in range(64):
            key=tuple(abs(g['spectrum'][i^j]) for j in range(64))
            need(key not in patterns,'signature')
            patterns[key]=(g['deck'],g['half'],i)
    need(len(patterns)==256 and len(by_b)==4,'tables')
    def invert(bits,domain,deck):
        x=sum(bits[k]<<i for i,k in enumerate(info['fields']))
        z=((x-domain*153973)*pow(2*domain+3,-1,m))%m
        t=((z-b.p.PLANS[deck]['nonce'])*pow(s.COEFF,-1,m))%m
        need(t<info['upper'],'tag')
        return (deck,*divmod(t,510))
    total=0
    for deck,i in sorted(set(s.SAMPLE+[(0,0),(1,0),(0,86079),(1,86079)])):
        for tile in range(510):
            q=s.theoretical(info,deck,i,tile)
            d,h=by_b[tuple(q['absolute_B'][:64])]
            need(h==0 and invert(q['stored_signs'],1,d)==(deck,i,tile),'first A row and B')
            c=q['first_column'][:64]
            d,h,j=patterns[tuple(map(abs,c))]
            spec=info['groups'][2*d+h]['spectrum']
            values=[x*spec[u^j] for u,x in enumerate(c)]
            need(h==0 and all(values),'row signs')
            need(invert([int(y<0) for y in values],4,d)==(deck,i,tile),'first output column')
            total+=1
    return total
def corrupt(mode,segment,doc):
    n=0
    for path in [('scope',),('device',),('archive',)]+[('checks',k) for k in doc['checks']]+[
        ('source',k) for k in doc['source']]+[('summary',k) for k in doc['summary']]:
        t=json.loads(enc(doc));q=t
        for k in path[:-1]:q=q[k]
        x=q[path[-1]]
        q[path[-1]]=x+[0] if type(x) is list else x+'0' if type(x) is str else int(x)+1
        refuse(v.check_doc,t,mode,segment);n+=1
    # False vs zero, an unscoped extra metric and cross-run receipt replacement.
    for name,x in [('device',0),('timed_ns',1),('throughput',3352)]:
        t=dict(doc);t[name]=x;refuse(v.check_doc,t,mode,segment);n+=1
    t=dict(segment);t['pages']=t['pages'][::-1]
    refuse(v.check_doc,doc,mode,t);n+=1
    t['pages'][0]=t['pages'][1]
    refuse(b.proof,mode,t);n+=1
    return n
def main():
    need(len(sys.argv)==1,'no arguments')
    panels=v.check_native();cases=inverse(panels)
    print('Quartets by support',groups(),'inverse checks from both sides',cases)
    records=b.segments()
    n=0
    for k in b.MODES:
        d=json.loads((b.HERE/(k+'88.json')).read_bytes())
        v.check_doc(d,k,records[k]);n+=corrupt(k,records[k],d)
    print('Altered replay claims rejected',n)
if __name__=='__main__':main()
