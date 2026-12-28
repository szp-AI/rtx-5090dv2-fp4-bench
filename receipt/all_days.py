"""Count unresolved tails across every complete, integer-aligned day.
Only aggregate counts. No timestamps, raw logs, device access or pool interactions.
"""
from collections import Counter
from pathlib import Path
import argparse
from bisect import bisect_right
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from receipt_tail import DEFAULT, upstream, need, audit, joint_prefix


def scan(data, review):
    log = review.Log(data)
    days = log.right - log.left - review.DAY + 1
    need(days > 0, 'incomplete recording')
    total, pending = [], []
    for part in data['parts']:
        joint_prefix(part["outcomes"], part["reports"], "ok")
        hits = [row[0] for row in part['outcomes'] if row[1] == 'ok']
        if hits:
            cutoff = part['reports'][-1][2]
            need(type(cutoff) is int and 0 <= cutoff <= len(hits), 'bad counter')
            total.extend(hits)
            pending.extend(hits[cutoff:])
    def count(seq, end):
        return bisect_right(seq, end) - bisect_right(seq, end-review.DAY)
    frequencies = Counter()
    which = {}
    for t in range(log.left + review.DAY, log.right + 1):
        key = (count(total, t), count(pending, t))
        frequencies[key] += 1
        which.setdefault(key, t)
    # Compare to the unmodified independent change-point sweep.
    old = review.rolling(data['parts'], log.left, log.right)
    need(old['windows'] == sum(frequencies.values()) == days, 'coverage')
    need(old['maximum'] == max(a for a, b in frequencies), 'maximum')
    result = {'schema':'prl-tail-distribution-1', 'seconds':review.DAY, 'unit':review.WORK,
              'target':review.TARGET, 'histogram':[[a,b,n] for (a,b),n in sorted(frequencies.items())]}
    summary = validate(result)
    need(old['pass_count'] == summary['raw_hits'], 'threshold')
    for key in {max(which), max(which, key=lambda v:v[0]-v[1]), max(which,key=lambda v:v[1])}:
        proof = audit(data, which[key]-review.DAY, review)
        need((proof['raw_receipts'],proof['unconfirmed']) == key, 'session replay')
    return result


def validate(doc):
    need(doc['schema']=='prl-tail-distribution-1' and doc['seconds']==86400 and
         doc['unit']==2**53 and doc['target']==3837, 'contract')
    rows = doc['histogram']
    need(rows and all(len(row)==3 and all(type(v) is int for v in row) for row in rows), 'integer triplets')
    need(all(0 <= b <= a and n>0 for a,b,n in rows) and
         all(p[:2]<q[:2] for p,q in zip(rows,rows[1:])), 'histogram bins')
    maximum = max(a for a,b,n in rows)
    supported = max(a-b for a,b,n in rows)
    return dict(windows=sum(n for a,b,n in rows), affected=sum(n for a,b,n in rows if b),
                max_tail=max(b for a,b,n in rows), max_raw=maximum, max_supported=supported,
                raw_hits=sum(n for a,b,n in rows if a>=3837),
                supported_hits=sum(n for a,b,n in rows if a-b>=3837),
                max_supported_th=supported*2**53/(86400*10**12),
                pool_verified=None, qualified=None)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path)
    p.add_argument('--save',type=Path)
    p.add_argument('--validation-dir',type=Path,default=DEFAULT)
    a = p.parse_args()
    if a.input:
        r = upstream(a.validation_dir)
        doc = scan(r.read(a.input), r)
        if a.save:
            with a.save.open('x', encoding='ascii', newline='\n') as f:
                f.write(json.dumps(doc, separators=(',',':'))+'\n')
    else:
        need(not a.save, 'need a filtered log')
        doc = json.loads(Path(__file__).with_name('counts.json').read_bytes())
    print(json.dumps(validate(doc), indent=2))
