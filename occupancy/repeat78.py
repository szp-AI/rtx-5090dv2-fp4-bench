"""Read-only R78 pair diagnostic and conditional paired-four-v1 supplement."""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import residency as main

PIN = '0019ef1502dc99a1f16958bd91635b84a9773325a95421985c6ac487bf700a31'
TIMERS = ('wall_ns', 'inside_ns', 'event_ns')
TAGS = ('q0', 'free', 'level', 'half')


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def capture(path):
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == PIN, 'wrong R78 capture')
    doc = json.loads(gzip.decompress(raw))
    rows = doc['rows'][12:]
    cp = doc['checkpoints'][37:-2]
    need(len(rows) == 2304 and len(cp) == 4608, 'coverage')
    pairs = defaultdict(list)
    excluded = set()
    for j,r in enumerate(rows):
        pos = j % 16
        need(pos == r['slot'] and r['errors'] == 0 and r['boundaries'] is True, 'row')
        need(r['include_start'] <= cp[2*j][0] <= r['begin_ns'] and
             r['end_ns'] <= cp[2*j+1][0] <= r['checked_ns'], 'guard mapping')
        if pos < 2:
            continue
        same = r['tag'] == rows[j-2]['tag']
        need(same == (pos in (5,9,13)), 'slot identity')
        if not same:
            continue
        excluded.update((pos-2,pos))
        if r['phase'] != 'plain':
            continue
        need(rows[j-2]['phase']=='plain' and r['index']==rows[j-2]['index'], 'cross segment')
        tag = r['tag']
        pairs[tag].append(j)
        if tag == 'half':
            mode = 'off' if doc['groups'][j//48] is None else 'flanks'
            pairs[mode].append(j)
            if all(x[1] == -1 for x in cp[2*j-5:2*j+1]):
                pairs['no_poll'].append(j)
            pairs['slot'+str(pos)].append(j)
            pairs['input'+str(r['index'])].append(j)
            pairs['turn'+str(j//576)].append(j)
            pairs['middle_'+rows[j-1]['tag']].append(j)
    def paired(indices):
        # Fast-fast, fast-slow, slow-fast, slow-slow. Same labels on three clocks.
        def label(j):
            x = {int(rows[j][t] > 33_000_000) for t in TIMERS}
            need(len(x)==1, 'classification differs')
            return x.pop()
        hist = Counter(2*label(i-2)+label(i) for i in indices)
        return [[hist[k] for k in range(4)],
                [sum(rows[i][t]-rows[i-2][t] for i in indices) for t in TIMERS]]
    def retained(tag):
        q = [r for r in rows if r['phase']=='plain' and r['tag']==tag and r['slot'] not in excluded]
        need(len(q)==300 and set(Counter((r['index'], r['slot']) for r in q).values())=={5},
             'unbalanced retained rows')
        return [len(q),*[sum(r[t] for r in q) for t in TIMERS]]
    return dict(pairs={k:paired(v) for k,v in pairs.items()},
                outside={k:retained(k) for k in TAGS})


def match(plan):
    # Fix input, direction, absolute score position, lag 1, 3 and 4.
    cells = defaultdict(dict)
    for i,(stage,x,side,pair,step,pos,kib) in enumerate(plan):
        if (stage,pair,kib) != ('score',0,29) or plan[i-1][-1] != 14:
            continue
        key = x,side,(i-6)%20-4,plan[i-3][-1],plan[i-4][-1]
        k = plan[i-2][-1]
        need(k not in cells[key], 'duplicate exposure')
        cells[key][k] = i
    pairs = sorted([c[14],c[29]] for c in cells.values() if len(c)==2)
    need(len(cells)==112 and len(pairs)==16, 'paired support')
    return pairs


def run(path, times=None):
    plan,_ = main.trial_plan(main.BALANCED)
    pairs = match(plan)
    report = capture(path)
    by_side = {}
    for side in (0,1):
        group = [(a,b) for a,b in pairs if plan[a][2]==side]
        by_side[str(side)] = [len(group),sum(b>a for a,b in group),sum(b-a for a,b in group)]
        if times is not None:
            by_side[str(side)].append([sum(times[b][j]-times[a][j] for a,b in group)
                                      for j in range(3)])
    other = json.loads(subprocess.check_output(
        ['node',Path(__file__).with_suffix('.cjs'),path],
        input=json.dumps([plan,times]).encode(),timeout=30))
    need(other==[report,pairs,by_side], 'replays disagree')
    return dict(r78=report, balanced=by_side, qualification=None)


def sealed(root, file):
    plan = main.checks(root)
    doc = json.loads(gzip.decompress(file.read_bytes()))
    need(doc.get('profile')==main.BALANCED, 'unmatched plan')
    assessment = main.verify(plan,doc)
    need(assessment['status']=='SCREEN_ONLY' and assessment['evaluable'], 'review required')
    return [[r[k] for k in ('wall_ns','inner_ns','event_ns')] for r in doc['rows']]


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path)
    p.add_argument('--sealed',nargs=2,type=Path,metavar=('ROOT','COMPLETE_BALANCED_GZ'))
    args = p.parse_args()
    print(json.dumps(run(args.capture,sealed(*args.sealed) if args.sealed else None),indent=2))
