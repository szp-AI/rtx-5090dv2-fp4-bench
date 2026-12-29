"""Post-replay contrast of the four R70 arms. Pure offline aggregates."""
from fractions import Fraction
import argparse
import gzip
import hashlib
import json
from pathlib import Path

PIN = '6fb115218b21f3e0f5455c6b80eae25ada7f19bb3a731967a88694e324a91990'
TAGS = ('base','copy','late','both')


def require(x):
    if not x:
        raise ValueError('R70 matched data required')


def measure(parts):
    wall = [s['end_ns'] - s['start_ns'] for s in parts]
    u = [sum(row[8] for row in s['rows']) for s in parts]
    kernel = [sum(row[10] for row in s['rows']) for s in parts]
    width = []
    for delta in range(-3, 4):
        ds = []
        for s in parts:
            rows = s['rows']
            # No pairing across drains or segments.
            ds.extend(rows[i][8]-rows[i+delta][10] for i in range(4,44))
        ds.sort()
        require(len(ds) == 320)
        width.append(ds[288]-ds[32])
    return dict(prep=u, kernel=kernel, wall=wall, widths=width)


def contrast(base, variant):
    def change(x,y):
        # Signed duration changes. Negative means less elapsed time.
        return float(100*(Fraction(sum(y),sum(x))-1))
    a,b = base['prep'], variant['prep']
    c,d = base['wall'], variant['wall']
    return dict(prep_pct=change(a,b), wall_pct=change(c,d),
                faster_prep_blocks=sum(x>y for x,y in zip(a,b)),
                faster_wall_blocks=sum(x>y for x,y in zip(c,d)),
                lost_on_wall_after_prep_drop=sum(
                    p>q and t<v for p,q,t,v in zip(a,b,c,d)))


def audit(raw):
    require(hashlib.sha256(raw).hexdigest() == PIN)
    d = json.loads(gzip.decompress(raw))
    require(d['complete'] is True)
    matched = {}
    for s in d['segments']:
        phase,h,block,tag,start,n = s['run']
        if phase == 'warm':
            continue
        require(phase=='paired' and tag in TAGS and n==len(s['rows'])==48)
        group = matched.setdefault((h,block,start), {})
        require(tag not in group)
        group[tag] = s
    require(len(matched)==8 and all(set(g)==set(TAGS) for g in matched.values()))
    result = {k:measure([g[k] for g in matched.values()]) for k in TAGS}
    summary = {k:dict(widths_ns=v['widths'], **{
        field+'_mean_ns':sum(v[field])/384 for field in ('prep','kernel','wall')
    }) for k,v in result.items()}
    pairs = [('base','copy'),('late','both'),('base','late'),('copy','both')]
    return dict(summary=summary, changes={x+'_to_'+y:contrast(result[x],result[y])
                                         for x,y in pairs}, qualification=None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    print(json.dumps(audit(parser.parse_args().capture.read_bytes()),indent=2))
