"""Offline replication. Use python -I -B progress/test_windows.py REPO.

If public data are in two separate checkouts, pass REPO (root K780 files
and progress/sync.cjs) followed by RELEASE (r38, r42, r46, r49, r57, r58).
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import entry
import placement
import queue_audit
import rotation


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def node(name, *args):
    return json.loads(subprocess.check_output(['node',HERE/name,*args]))


def cuts(root):
    decoder = root/'r58/windows.py'
    require(sha256(decoder.read_bytes()).hexdigest() ==
            'bf5cabb7b083a06c4b83f793348e2e116a3a6849e130aaba20b9cb447c88921d','R58')
    traces = runpy.run_path(str(decoder))['traces']
    out = []
    for case, warps, grid in traces():
        n = len(grid)
        require(warps*n == 1360 and all(len(r)==129 for r in grid),'marker count')
        times = list(zip(*grid,strict=True))
        durations = [max(col)-min(times[0]) for col in times[1:]]
        spread = [max(col)-min(col) for col in times]
        unit = n*warps*2048*32768
        lengths = range(1,129)
        slack = [k*unit//3352000-t for k,t in enumerate(durations,1)]
        # Starting with the full envelope, charge only the overlap at each
        # interior cut. The independent path adds up the individual envelopes.
        total = [durations[-1]+sum(spread[w:128:w]) for w in lengths]
        fastest = min(lengths,key=lambda k:F(durations[k-1],k))
        last = max((k for k in lengths if slack[k-1]>=0),default=0)
        out.append(dict(case=case, paths=n, maxSlack=max(slack), argmax=1+slack.index(max(slack)),
                        fastestThroughputK=fastest, longestPassingK=last,
                        elapsed_ns=durations, slack_ns=slack, cut_ns=spread, sync_ns=total))
    return out


def check_traces(repo,root):
    data = cuts(root)
    require(len(data)==17 and data==node('cuts.cjs',root,repo/'progress'),'17 grids')
    common = [min(v) for v in zip(*(d['slack_ns'] for d in data),strict=True)]
    require([i for i,x in enumerate(common,1) if x>=0] == list(range(2,18)), 'common prefix')
    require(max(common) == common[16] == 55514 and common[17] == -248106,'prefix slack')
    require(Counter(d['longestPassingK'] for d in data)=={17:2,18:2,25:13},'prefix ends')
    require(all(d['argmax']==d['longestPassingK'] for d in data),'per-run maximum')
    require(max(max(d['slack_ns'][25:]) for d in data)==-136810,'wider prefixes')
    excess = [d['sync_ns'][63]-d['elapsed_ns'][-1] for d in data]
    require((min(excess),max(excess)) == (312416,698976),'midpoint spread')
    result = entry.report(root)
    require(result==node('entry.cjs',root),'launch timing')
    require(len(result['rows'])==16,'geometry')
    for d in data:
        if d['case'][0]=='warp':
            _,number,blocks=d['case']
            row=next(r for r in result['rows'] if r['kind']=='fp4' and
                     r['input']==int(number>=60) and r['blocks']==blocks)
            require((row['slack_w'],row['slack_ns'],row['peak_w'])==
                    (d['argmax'],d['maxSlack'],d['fastestThroughputK']),'joint prefix')
    gaps = placement.report(root)
    require(gaps==node('placement.cjs',root),'15 gap labels')
    coherent=[(v['run'],v['first_j'],v['last_j']) for v in gaps['rows'] if v['coherent']]
    require(coherent==[(44,17,17),(60,17,17)],'coherent gaps')
    print('FP4 shortest common entry and maximum margin (segments, ns):',2,max(common))
    print('FP4 actual screen:',result['summary']['fp4'])
    print('Gap structure:',gaps['summary'])


def check_rotation():
    plan=list(rotation.order())
    rotation.check(plan)
    def inspect(rows):
        return subprocess.run(['node',HERE/'rotation.cjs'],input=json.dumps(rows).encode(),
                              capture_output=True,timeout=20)
    ok=inspect(plan)
    require(ok.returncode==0 and json.loads(ok.stdout)['transition_cells']==256,'rotation')
    for pos,col,value in [(0,4,8),(3,3,0),(32,5,2),(170,2,99)]:
        changed=deepcopy(plan)
        changed[pos][col]=value
        require(inspect(changed).returncode!=0,'rotation mutation')
    print('Schedule only:',json.loads(ok.stdout))


def check_queue(repo):
    rows=queue_audit.measure(repo)
    require(rows==node('queue.cjs',repo),'315 batches and 357 single launches')
    for clock,raw,slower in [('wall',2,13),('event',4,5)]:
        s=queue_audit.summary(rows,'fp4sp',clock)
        require(s['shortest']==[raw] and s['shortest_equal']==[4],'ordering')
        require(s['omit_two_4_slower']==slower and s['equal_4_minus_1_after_first_19_ns']>0,
                'round sensitivity')
        print('FP4',clock,'winner / equal predecessor weights / omit two reversals:',
              raw,4,slower,'of 210')


if __name__ == '__main__':
    if not (sys.flags.isolated and sys.dont_write_bytecode and 2<=len(sys.argv)<=3):
        raise SystemExit('usage: python -I -B test_windows.py REPO [RELEASE]')
    repo, release=Path(sys.argv[1]).resolve(),Path(sys.argv[-1]).resolve()
    check_traces(repo,release)
    check_rotation()
    check_queue(repo)
    subprocess.run([sys.executable,'-I','-B',HERE/'test_hold.py',repo],check=True)
    print('PASS: public replay only. No qualification.')
