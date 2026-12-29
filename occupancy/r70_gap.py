"""Conditional bounds on time between adjacent compute events, R70 only."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

PIN = '6fb115218b21f3e0f5455c6b80eae25ada7f19bb3a731967a88694e324a91990'


def witness(rows, deferred):
    # A concrete placement using the recorded component lengths. The host
    # bounds are one-sided. This is not a reconstruction of actual starts.
    up = core = down = 0
    for i,r in enumerate(rows):
        u,p,k,t,w = r[8:13]
        start = max(r[1], up, core-u-p, down-u-p-k-t)
        if deferred and i+1 < len(rows):
            start = max(start, rows[i+1][2]-u-p-k-t)
        up = start+u
        core = up+p+k
        down = core+t+w
        if down > r[5]:
            raise ValueError('no nominal placement')


def bounds(rows, permille):
    # Picoseconds. Treat errors as independent, even on adjacent events.
    pad = 2_000_000 if permille else 0
    def lo(x):
        return max(0, (1000-permille)*x-pad)
    def hi(x):
        return (1000+permille)*x+pad
    gaps = []
    for a,b in zip(rows,rows[1:]):
        # Each stream's next start cannot precede its preceding stop.
        up = lo(b[8])+lo(b[9])-hi(a[9])-hi(a[10])
        down = lo(a[11])+lo(a[12])-hi(b[10])-hi(b[11])
        gaps.append(max(0,up,down))
    envelope = 1000*(rows[-1][5]-rows[0][1])
    edge = sum(map(lo,rows[0][8:10]+rows[-1][11:13]))
    upper = envelope-edge-sum(lo(r[10]) for r in rows)
    if sum(gaps)>upper:
        raise ValueError('inconsistent clocks')
    return [sum(gaps), upper, sum(g>0 for g in gaps)]


def run(capture):
    raw = capture.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError('wrong R70 input')
    segments = json.loads(gzip.decompress(raw))['segments']
    groups = {}
    for s in segments:
        phase,h,b,tag,start,n = s['run']
        if phase=='paired':
            witness(s['rows'],tag in ('late','both'))
            groups.setdefault((h,b,start),{})[tag] = s['rows']
    if len(groups)!=8 or any(set(g)!={'base','late','copy','both'} for g in groups.values()):
        raise ValueError('unmatched blocks')
    result = {}
    for error in (0,1,5,10):
        matched = [{k:bounds(r,error) for k,r in g.items()} for g in groups.values()]
        independent = json.loads(subprocess.check_output(
            ['node',Path(__file__).with_suffix('.cjs'),capture,str(error)],timeout=30))
        if independent!=matched:
            raise ValueError('replays disagree')
        def means(tag):
            values = [m[tag] for m in matched]
            return [sum(row[i] for row in values)/8e9 for i in (0,1)]+[sum(row[2] for row in values)]
        delta = [m['base'][0]-m['late'][1] for m in matched]
        result[error] = dict(mean_ms_and_positive_count={k:means(k) for k in sorted(matched[0])},
                             mean_reduction_floor_ms=sum(delta)/8e9,
                             worst_reduction_floor_ms=min(delta)/1e9,
                             separated=sum(d>0 for d in delta))
    return dict(qualification=None,blocks=8,transitions_per_arm=376,permille=result)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path)
    print(json.dumps(run(p.parse_args().capture),indent=2))
