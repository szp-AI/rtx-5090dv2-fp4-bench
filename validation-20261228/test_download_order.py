"""CPU-only time windows. No input manifests, GPU access, or rate verdict."""
import itertools
import json
from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import stream_review as review

MS = 10**6


def packet(n, high=30):
    for i in range(n):
        t = i*21*MS
        yield [t,t+150000,t+200000,t+300000,t+62*MS,t+62200000,t+62500000,
               MS//2,20*MS,(2 if i%2 else high)*MS]


def direct(rows, wide):
    # Eliminate the download variables. For every pair i < j the
    # earliest end of i must fit the latest possible read span of j.
    # Independently enumerate each possible upload-chain origin.
    def floor(t):
        return max(0,99*t-100*MS) if wide else 100*t
    core = [0]
    ends = []
    for j, r in enumerate(rows):
        ceiling = 101*r[9]+100*MS if wide else 100*r[9]
        upload = max(101*rows[i][1]+sum(floor(v[7]) for v in rows[i:j+1])
                     for i in range(j+1))
        stop = max(upload, core[-1])+floor(r[8])
        for previous in ends:
            stop = max(stop, previous-ceiling)
        core.append(stop)
        ends.append(stop+floor(r[9]))
        if max(ends)>101*r[4]+100*MS:
            return j
    return None


def audit(cases):
    js = """
      const assert=require('node:assert/strict'), m=require('./stream_exact.cjs');
      const cases=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
      console.log(JSON.stringify(cases.map(r=>{
        const ok=m.orderedDownloads(r);
        if (ok) m.requireOrderedDownloads(r);
        else assert.throws(()=>m.requireOrderedDownloads(r), /download order/);
        return [ok,m.orderedDownloads(r,true)];
      })));
    """
    answers = json.loads(subprocess.check_output(
        ['node','-e',js], cwd=ROOT, input=json.dumps(cases).encode(), timeout=60))
    for rows, answer in zip(cases, answers, strict=True):
        for wide in (False,True):
            expected = direct(rows,wide)
            assert review.ordered_downloads(rows,wide) == expected
            assert (expected is None) == answer[int(wide)]
        assert not answer[0] or answer[1]
        try:
            review.require_ordered_downloads(rows)
        except ValueError:
            assert not answer[0]
        else:
            assert answer[0]


def main():
    data = list(packet(32))
    review.serial(data)
    for i in range(17):
        assert review.ordered_downloads(data[i:i+16],True) is None
    assert review.ordered_downloads(data) == 6
    assert review.ordered_downloads(data,True) == 16
    # The old local check and both ordered models permit overlap.
    overlap = list(packet(32,21))
    assert review.ordered_downloads(overlap) is None
    assert overlap[0][9] > overlap[1][8]  # spans can overlap
    nominal_only = list(packet(32,26))
    assert review.ordered_downloads(nominal_only) == 22
    assert review.ordered_downloads(nominal_only,True) is None
    # This tiny perturbation flips only the nominal boundary.
    edge = [[0,0,0,0,100*MS,100*MS,100*MS,MS,100*MS,MS]]
    late = [edge[0].copy()]
    late[0][8] += 1
    assert review.ordered_downloads(edge) is None
    assert review.ordered_downloads(late) == 0
    cases = [edge,late,data,overlap,nominal_only]+[data[i:i+16] for i in range(17)]
    for spans in itertools.product([1,2,21,30,41], repeat=4):
        rows = list(packet(4))
        for r, w in zip(rows,spans):
            r[9] = w*MS
        cases.append(rows)
    rng = random.Random(731)
    for _ in range(512):
        rows = list(packet(rng.randint(1,12)))
        for r in rows:
            r[7:] = [rng.randint(1,b*MS) for b in (23,24,37)]
        cases.append(rows)
    audit(cases)
    print('Synthetic only:',len(cases),'cases, two models, three algorithms')


if __name__ == '__main__':
    main()
