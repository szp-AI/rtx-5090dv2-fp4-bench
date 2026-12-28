"""Offline occupancy replay. No device or external processes beyond an optional Node check.

A, W, R must be simultaneous active SM cycles, active warp cycles and
eligible warp cycles. Results are conditional on exact additive totals with
1 <= active <= capacity and 0 <= eligible <= active on each active SM cycle.
The constructed histograms establish sharpness only for this aggregate model.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from types import ModuleType
import argparse
import gzip
import json
import subprocess

H = (25,33,41,45)
READY = (0,1,2,3,48)
BASE = 'r38/g1'
PINS = {
    'wave01/waves.json.gz':'d815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c',
    'wave01/watch.json':'52530da6b4fc55f59cd8b73980476e200282d966a7881e0d38ea01d6f43be3ef',
    'wave_audit.py':'b100b6a5aae3ba6e52984a17640db0aa35934df9e8942aaf3a4511a2cc2af065',
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def validate(a,w,r,h,e,cap):
    need(all(type(v) is int for v in (a,w,r,h,e,cap)), 'integer counts')
    need(a>0 and a<=w<=a*cap and 0<=r<=w, 'aggregate counts')
    need(2<=h<=cap<=48 and (0<=e<h or e==cap), 'threshold')


def witness(hist,a,w,r,h,e,cap):
    """Verify a sparse histogram mapping (active, eligible) to multiplicity."""
    need(all(1<=x<=cap and 0<=y<=x and type(n) is int and n>0
             for (x,y),n in hist.items()), 'cycle state')
    need((sum(hist.values()),sum(x*n for (x,y),n in hist.items()),
          sum(y*n for (x,y),n in hist.items())) == (a,w,r), 'inconsistent totals')
    return sum(n for (x,y),n in hist.items() if x>=h and y<=e)


def distribute(rows, extra, column, ceiling):
    """Fill the available slots of whole groups, then at most one partial cycle."""
    out = Counter()
    for key, count in rows.items():
        if not count:
            continue
        per_cycle = ceiling(key)-key[column]
        if per_cycle == 0:
            out[key] += count
            continue
        take = min(extra, count*per_cycle)
        whole, tail = divmod(take,per_cycle)
        extra -= take
        for inc,n in ((per_cycle,whole),(tail,int(tail>0)),(0,count-whole-int(tail>0))):
            if n:
                modified = list(key)
                modified[column] += inc
                out[tuple(modified)] += n
    need(extra==0,'unallocated counts')
    return out


def minimum(a,w,r,h,e,cap=48):
    """Construct a minimizing witness by two monotone searches.

    First minimize how many cycles require h or more active warps.
    Then maximize how many of those can have more than e eligible.
    There is no ordering constraint or claimed trace reconstruction.
    """
    validate(a,w,r,h,e,cap)
    lo,hi = 0,a
    while lo < hi:
        mid = (lo+hi)//2
        if mid*cap+(a-mid)*(h-1) < w:
            lo = mid+1
        else:
            hi = mid
    high = lo
    lo,hi = 0,0 if e==cap else high
    while lo < hi:
        mid = (lo+hi+1)//2
        if mid*(e+1) <= r:
            lo = mid
        else:
            hi = mid-1
    exempt = lo
    base = {(h,e+1):exempt,(h,0):high-exempt,(1,0):a-high}
    used = high*h+(a-high)
    need(used<=w,'infeasible active count')
    m = distribute(base,w-used,0,lambda k:cap if k[0]>=h else h-1)
    m = distribute(m,r-exempt*(e+1),1,lambda k:k[0])
    value = witness(m,a,w,r,h,e,cap)
    need(value == high-exempt,'bad certificate')
    return value,m


def all_high(a,w,r,h,e,cap=48):
    """Construct a second explanation with every cycle in the selected event."""
    validate(a,w,r,h,e,cap)
    need(w>=a*h and r<=a*e,'not every cycle can qualify')
    m = distribute({(h,0):a},w-a*h,0,lambda k:cap)
    m = distribute(m,r,1,lambda k:min(e,k[0]))
    need(witness(m,a,w,r,h,e,cap)==a,'upper certificate')
    return m


def load(root):
    folder = root/BASE
    def read(name):
        file = folder/name
        b = file.read_bytes()
        need(not file.is_symlink() and sha256(b).hexdigest()==PINS[name],name)
        return b
    module = ModuleType('public_audit')
    module.__file__ = str(folder/'wave_audit.py')
    exec(compile(read('wave_audit.py'),'wave_audit.py','exec'),module.__dict__)
    doc = json.loads(gzip.decompress(read('wave01/waves.json.gz')))
    watch = json.loads(read('wave01/watch.json'))
    # The archived audit checks both independent ranges. Only the occupancy
    # group's own rows are used below. Do not join times or tensor counts.
    need(module.replay(doc,watch,full=False)['ranges']==68,'original replay')
    return doc


def report(root):
    data = load(root)
    group = data['ranges']['occupancy']
    rows = [r for r in data['rows'] if r['phase']=='occupancy']
    result = []
    for row,rec in zip(rows,group['raw'],strict=True):
        tag,side = row['tag'],row['side']
        E,A,W,P,I,R = rec['counters']
        need(all(type(v) in (float,int) and int(v)==v and 0<v<2**53 for v in (E,A,W,R)),
             'loss of exact integer representation')
        E,A,W,R = map(int,(E,A,W,R))
        need(W<=data['images'][tag]['resident_ctas']*(data['images'][tag]['nt']//32)*A,
             'active warp count beyond recorded launch capacity')
        lower = [[minimum(A,W,R,h,e)[0] for e in READY] for h in H]
        result.append(dict(tag=tag,side=side,E=E,A=A,W=W,R=R,lower=lower))
    need(len(result)==34,'occupancy count')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('release',type=Path)
    p.add_argument('--node',action='store_true')
    opts = p.parse_args()
    root = opts.release.resolve()
    result = report(root)
    if opts.node:
        path = Path(__file__).with_name('warp_check.cjs')
        ref = json.loads(subprocess.check_output(['node',path,root],timeout=30))
        need(ref==result,'independent bound mismatch')
    print(json.dumps(dict(conditional=True,qualification=None,thresholds=H,
                          eligible_max=READY,rows=result),separators=(',',':')))


if __name__ == '__main__':
    main()
