"""Conditional overlap bounds on pinned R70/73/74 captures, no device calls."""
import argparse
import base64
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess

SOURCES = {
    'r70/capture70.json.gz': '6fb115218b21f3e0f5455c6b80eae25ada7f19bb3a731967a88694e324a91990',
    'r73/first73.json.gz': '59b7bbc1bf45d5aad040a9510d22440ea98e87de5c4c71b7f2f0f848b6d6f73e',
    'r73/second73.json.gz': 'f4e69f26e8d52a06538116caf4a1a4aa878afc0637226334c514b70d03c990ab',
    'r74/catalog74.json': '0bcd6e4c17a0ed5d344ccb013fa7eb390f82c5304d7eafdd3cd4b9a47ba89b31'
}
RATES = (0, 1, 5, 10)


def verify(data, pin):
    if sha256(data).hexdigest() != pin:
        raise ValueError('capture mismatch')
    return data


def segments(root):
    for path,pin in SOURCES.items():
        raw = verify((root/path).read_bytes(),pin)
        if path.endswith('.gz'):
            for s in json.loads(gzip.decompress(raw))['segments']:
                if s['run'][0] == 'paired':
                    yield path[:3]+'/'+s['run'][3], s
        else:
            for tag,meta in json.loads(raw).items():
                parts = []
                for v in meta['parts']:
                    part = verify((root/'r74'/v['name']).read_bytes(), v['stored'])
                    b = base64.b64decode(json.loads(gzip.decompress(part))['bytes'], validate=True)
                    parts.append(verify(b,v['raw']))
                blob = verify(b''.join(parts),meta['capture'])
                doc = json.loads(verify(gzip.decompress(blob),meta['logical']))
                yield 'r74/'+tag, doc['segment']


def bound(rows, rate):
    # ps. G is an upper bound on the SUM of all compute gaps in this segment.
    def lo(x):
        return max(0, (1000-rate)*x-2_000_000)
    def hi(x):
        return (1000+rate)*x+2_000_000
    g = (rows[-1][5]-rows[0][1])*1000 - sum(lo(r[10]) for r in rows)
    g -= sum(map(lo, rows[0][8:10]+rows[-1][11:13]))
    if g < 0:
        raise ValueError('negative gap budget')
    # Distribute a penalty for unknown gaps via seven rational upper bounds
    # on the overlap loss. All bounds must hold for the same placement.
    loss = {z:z*g for z in (0,1,2,4,8,16,32)}
    first = second = total = 0
    for a,b,c in zip(rows, rows[1:], rows[2:]):
        u,p = c[8:10]
        k,v = b[10],a[10]
        total += hi(u)
        m = max(0, min(lo(u), lo(k)-hi(p)))
        first += m
        for z in loss:
            loss[z] += max(0,(32-z)*m-z*lo(p))
        second += max(0,min(lo(u),lo(v),lo(u)+lo(p)-hi(k),lo(k)+lo(v)-hi(p)))
    one = first-(min(loss.values())+31)//32
    two = max(0,second-2*g)
    if not 0 <= one <= one+two <= total:
        raise ValueError('inconsistent overlaps')
    return [total,one,two,g]


def fifo(rows, wide):
    # Weaker projection. Read covers the wait from kernel stop plus transfer.
    def lo(x):
        return max(0,99*x-100_000_000) if wide else 100*x
    up = end = down = 0
    for r in rows:
        read = r[11]+r[12]
        high = 101*read+100_000_000 if wide else 100*read
        up = max(up,101*r[1])+lo(r[8])
        end = max(max(end,up)+lo(r[10]),down-high)
        down = max(down,end+lo(read))
        if down > 101*r[5]+100_000_000:
            return False
    return True


def conflicts(rows):
    def lo(x):
        return max(0,99*x-100_000_000)
    def step(i,j):
        return max(lo(j[10]),lo(i[11]+i[12])-101*(j[11]+j[12])-100_000_000)
    return sum(lo(a[10])+step(a,b)+step(b,c)+lo(c[11]+c[12]) >
               101*(c[5]-a[1])+100_000_000 for a,b,c in zip(rows,rows[1:],rows[2:]))


def review(root):
    records = {}
    for key,s in segments(root):
        r = s['rows']
        rec = dict(n=len(r), wall=s['end_ns']-s['start_ns'], event=sum(v[10] for v in r),
                   bounds=[bound(r,t) for t in RATES])
        if key.startswith('r74/'):
            rec['fifo'] = [fifo(r,False), fifo(r,True), conflicts(r)]
        records.setdefault(key,[]).append(rec)
    other = json.loads(subprocess.check_output(['node',Path(__file__).with_suffix('.cjs'),root]))
    if other != records:
        raise ValueError('independent replay differs')
    result = {}
    for key,group in sorted(records.items()):
        n = sum(s['n'] for s in group)
        summary = dict(segments=len(group), jobs=n, eligible=n-2*len(group),
                       wall_ns=sum(s['wall'] for s in group), event_ns=sum(s['event'] for s in group))
        if 'fifo' in group[0]:
            summary['nominal_relaxed_triple_conflicts'] = group[0]['fifo']
        for index,t in enumerate(RATES):
            # Truncate to basis points, including the per-segment minimum.
            totals = [s['bounds'][index] for s in group]
            bp = lambda x,y: 10000*x//y
            summary[str(t)] = [
                [bp(sum(x[j] for x in totals),sum(x[0] for x in totals)),
                 min(bp(x[j],x[0]) for x in totals)] for j in (1,2)]
        result[key] = summary
    return {'device_pass':None,'bounds_bp_pooled_and_minimum':result}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    print(json.dumps(review(p.parse_args().root),indent=2))
