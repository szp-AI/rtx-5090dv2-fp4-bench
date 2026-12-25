"""Finite exact integer intervals. Only geometry from lengths and start spread."""
from itertools import product
from collections import defaultdict
from numbers import Integral


def nonnegative(*values):
    if any(isinstance(x, bool) or not isinstance(x, Integral) or x < 0 for x in values):
        raise ValueError("expected non-negative integer timing")


def pair_values(a, b, j):
    """Return the attainable overlaps with either start order."""
    nonnegative(a, b, j)
    a, b, j = map(int, (a, b, j))
    return frozenset((max(0, min(a - j, b)), max(0, min(b - j, a))))


def limits(lo, hi, j):
    nonnegative(lo, hi, j)
    if hi < lo:
        raise ValueError("length extrema out of order")
    return max(0, int(lo)-int(j)), max(0, min(int(lo), int(hi)-int(j)))


def feasible(n, lo, hi, j, overlap):
    nonnegative(n, overlap)
    low, high = limits(lo, hi, j)
    if n <= 0:
        raise ValueError("empty group")
    if n == 1:
        return j == 0 and lo == hi == overlap
    if n == 2:
        return overlap in pair_values(lo, hi, j)
    return low <= overlap <= high


def exhaustive():
    # Enumerate actual interval endpoints independently. Include touching and disjoint.
    out = []
    for n in (1, 2, 3, 4):
        bound = 6 if n < 4 else 4
        seen = defaultdict(set)
        for starts in product(range(bound + 1), repeat=n):
            if min(starts) != 0:
                continue
            j = max(starts)
            for times in product(range(1, bound + 1), repeat=n):
                o = max(0, min(s + t for s, t in zip(starts, times)) - j)
                seen[min(times), max(times), j].add(o)
        checks = 0
        for lo in range(1, bound + 1):
            for hi in range(lo, bound + 1):
                for j in range(bound + 1):
                    truth = seen[lo, hi, j]
                    pred = {o for o in range(bound + 2) if feasible(n, lo, hi, j, o)}
                    if pred != truth:
                        raise AssertionError((n, lo, hi, j, pred, truth))
                    checks += bound + 2
        out.append((n, bound, checks))
    return out


def holdout_totals(batches):
    import numpy as np
    from k780_recovery_audit import OPS, check
    from k780_windows_holdout import GAPS
    allrows = [x for b in batches for x in b['rows']]
    out = {}
    for g in GAPS:
        q = [x for x in allrows if x['gap']==g]
        out[str(g)] = [len(q), *(round(sum(x['ev'][i] for x in q)/len(q)/1000,3) for i in (2,3))]
    out['change_512_pct'] = 100*(sum(x['ev'][3] for x in allrows if x['gap']==-1)/
                                 sum(x['ev'][3] for x in allrows if x['gap']==512)-1)
    for n in (51,52):
        cells = {}
        for x in allrows:
            if x['n']==n:
                block=cells.setdefault((x['tag'],x['mask']),{})
                block.setdefault(x['gap'],[]).append(x['ev'][3])
        check(len(cells)==24 and all(len(v[g])==4 for v in cells.values() for g in GAPS),'balance')
        data=np.array([[sum(cells[k][g]) for g in GAPS] for k in sorted(cells)])
        rng=np.random.default_rng(713029)
        ids=np.hstack([rng.integers(0,12,(20000,12)),rng.integers(12,24,(20000,12))])
        means=data[ids].sum(1)
        gain=100*(means[:,0:1]/means-1)
        out['n%d_gain'%n] = np.round(100*(data.sum(0)[0]/data.sum(0)-1),3).tolist()
        out['n%d_bootstrap'%n] = np.round(np.percentile(gain,(2.5,97.5),axis=0),3).tolist()
        for label, flag in (('below',True), ('at_or_above',False)):
            ns = [x['ev'][3] for x in allrows if x['n']==n and x['gap']<=128 and
                  (x['ev'][0]<1950000)==flag]
            out['n%d_%s_us'%(n,label)]=sum(ns)/len(ns)/1000 if ns else None
    for t in ('int8','fp4'):
        q=[x for b in batches for x in b['pure'] if x['tag']==t]
        ns=sum(x['ev'][0] for x in q)
        out[t]=[len(q),ns/1e6,sum(x['n']*8*2048*170*OPS[t] for x in q)/ns/1000]
    return out


def review(key):
    """Recompute timer intersections from per-SM endpoints in the public captures."""
    import hashlib
    import json
    import numpy as np
    from collections import Counter
    from k780_recovery_audit import checked, read, group, unpack, stats, check

    if key == 'holdout':
        from k780_windows_holdout import plan, SEED
        from k780_recovery_audit import BASE
        import gzip
        raw = BASE / 'k780_recovery_holdout.json.gz'
        check(hashlib.sha256(raw.read_bytes()).hexdigest() ==
              'c9912826d82c38ec432391a40ae2036fa57729b1a1b074311375ed2d28c3a65c','archived file')
        with gzip.open(raw, 'rt', encoding='utf-8') as fp:
            doc = json.load(fp)
        check(doc['seed'] == SEED and doc['short'] and doc['idle']['limit']==doc['last']['limit']==400
              and doc['gpu']=='NVIDIA GeForce RTX 5090 D v2' and doc['driver']=='595.79', 'incorrect holdout')
        expected = '8f45c05bb4e862a3400c4753eb71c50a241fac6d3974f197ac50128567ccf115'
        check(hashlib.sha256(json.dumps(plan(0), separators=(',', ':')).encode()).hexdigest() == expected,
              'plan changed')
        check(plan(0) == plan(1)[::-1], 'reverse run')
        from k780_recovery_audit import CUBINS, OPS
        check({k:v['compile_audit']['cubin_sha256'] for k,v in doc['profiles'].items()} == CUBINS, 'images')
        check(doc['cpu_sha256']=='2dd9a70f30d07de48b998d6e26cff2f30f831cac01eb45dd5ae2fd90b098a683','reference')
        check(doc['negative_and_positive']==[[k,b,0 if b else 43520] for k in ('scalar',*OPS)
                                             for b in (True,False)], 'lane validation')
        previous={x['mask'] for old in ('default','short','placement','chain')
                  for s in checked(old) for x in s['rows']}
        seeds={v[3] for v in plan(0)}
        check(len(seeds)==48 and not seeds.intersection(previous),'mask reuse')
        batches = doc['stages']
        check([s['side'] for s in batches] == [0, 1], 'sides')
        for s in batches:
            check(s['mhz'] == 0 and [(x['tag'], x['n'], x['gap'], x['mask'], x['inv']) for x in s['rows']]
                  == plan(s['side']), 'order')
            check(len(s['pure'])==12, 'pure checks')
            for x in s['pure']:
                stats(x,0,s['side'],True)
    else:
        read(key)
        batches = checked(key)
    counts = Counter()
    events = []
    for b in batches:
        for x in b['rows']:
            obs = stats(x, 0, b['side'], False)
            a = unpack(x['prior'], 3)
            m = group(x['mask'], x['inv'])
            starts, ends = a[:,0], a[:,1]
            dt = ends - starts
            # Purely a geometry stress test. SM numbering does not imply TPC membership.
            left, right = dt[::2], dt[1::2]
            j = abs(starts[::2] - starts[1::2])
            observed = np.maximum(0, np.minimum(ends[::2], ends[1::2]) -
                                  np.maximum(starts[::2], starts[1::2]))
            if_ab = np.maximum(0, np.minimum(left-j, right))
            if_ba = np.maximum(0, np.minimum(right-j, left))
            check(np.all((observed==if_ab) | (observed==if_ba)), 'pair geometry')
            counts['launches'] += 1
            counts['ordinal_pairs'] += len(observed)
            tensor_o = None
            for i, sel in enumerate((m, ~m, np.ones(170, dtype=bool))):
                st, le = starts[sel], dt[sel]
                o = max(0, int(ends[sel].min()-st.max()))
                low, high = limits(int(le.min()), int(le.max()), int(st.max()-st.min()))
                check(low<=o<=high, 'group geometry')
                counts['groups'] += 1
                counts['interior'] += int(low<o<high)
                if i==0:
                    tensor_o=o
            if x['tag'] in ('int8','fp4'):
                events.append(dict(n=x['n'], g=x['gap'], tag=x['tag'], side=b['side'],
                                   place=x.get('place'), event=int(x['ev'][0]), joint=tensor_o,
                                   longest=int(max(dt[m])), late=int(obs['late'])))
    extra = {'measurements':holdout_totals(batches)} if key=='holdout' else {}
    return dict(counts, **extra), events


def summary(events):
    def hit(rows):
        return [sum(x['late'] for x in rows),len(rows)]
    def tables(rows):
        r = {key:hit([x for x in rows if 1650000<=x[key]<1800000])
             for key in ('event','joint','longest')}
        r['both']=hit([x for x in rows if 1650000<=x['event']<1800000 and 1650000<=x['joint']<1800000])
        r['total']=hit(rows)
        r['below1950']=hit([x for x in rows if x['event']<1950000])
        r['atOrAbove1950']=hit([x for x in rows if x['event']>=1950000])
        return r
    near = [x for x in events if x['g']<=128]
    result = {'near':tables(near)}
    for col in ('n','side','tag'):
        for v in sorted({x[col] for x in near}):
            result[col+'_'+str(v)]=tables([x for x in near if x[col]==v])
    for n in (51,52):
        for p in (0,1,2):
            sub=[x for x in near if x['n']==n and x['place']==p]
            if sub:
                result['n%d_place%d'%(n,p)]=tables(sub)
        for g in (-1,0,64,128,256,512,1024):
            sub=[x for x in events if x['n']==n and x['g']==g and x['place'] is None]
            if sub:
                result['n%d_gap%d'%(n,g)]=tables(sub)
    return result


if __name__=='__main__':
    import json
    import sys
    print('integer grid',exhaustive())
    for key in sys.argv[1:] or ('default','short','placement'):
        k, data = review(key)
        print(key,json.dumps(k))
        print(json.dumps(summary(data),indent=2))
