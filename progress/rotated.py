"""Host protocol for a proposed R38 control. No driver or device entry point.

python -I -B rotated.py emits a schedule only. Local receipts stay private.
Position -1 always counts against time limits, never against the scored set.
"""
from base64 import b64encode, b64decode
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
import gzip
import json
import sys

KINDS = ('int8', 'fp4')
SEEDS = (748731, 297208)
BLOCKS = (1, 2, 4, 8)
ARMS = tuple(product(BLOCKS, (0, 1)))
SQUARE = ('04275361', '17643520', '25730146', '32167405',
          '41506237', '56024713', '63451072', '70312654')
OPS = dict(int8=2920577761280, fp4=11682311045120)
PLACED = dict(moved=0, sms=170, coincident=170, eligible=True)
LIMIT = 50_000_000_000


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def protocol(kind, seed):
    need(kind in KINDS, 'precision')
    index = SEEDS.index(seed)
    for turn, line in enumerate(SQUARE):
        seq = line[::-1] if index else line
        for j, key in enumerate(seq[0]+seq):
            blocks, detail = ARMS[int(key)]
            yield [kind, index, turn, j-1, blocks, detail]


def order():
    return [row for kind in KINDS for seed in SEEDS for row in protocol(kind, seed)]


def preflight():
    pairs = Counter(product(ARMS, repeat=2))
    cells = Counter(product(range(8), ARMS))
    for kind, seed in product(KINDS, SEEDS):
        rows = list(protocol(kind, seed))
        group, pos, prev, lead = (Counter() for _ in range(4))
        for i, (_, _, g, j, p, d) in enumerate(rows):
            a = p, d
            if j == -1:
                need(rows[i+1][4:] == [p, d], 'primer')
                lead[a] += 1
            else:
                group[g, a] += 1
                pos[j, a] += 1
                prev[tuple(rows[i-1][4:]), a] += 1
        need(group == pos == cells and prev == pairs and lead == Counter(ARMS), 'balance')


def pack(np, ids, ns, wall, detail):
    # IDs are per-launch ordinals, timestamps are relative nanoseconds.
    need(ids.shape == (1360,) and ns.shape == (1360, 129 if detail else 2), 'dimensions')
    need(ids.dtype.kind in 'iu' and ns.dtype.kind in 'iu' and
         ids.min() == 0 and ids.max() == 169 and ns.min() == 0 and
         0 < int(ns.max()) <= wall < 150_000_000, 'representation')
    raw = ids.astype('u1').tobytes() + ns.astype('<u4').tobytes()
    return dict(binary=b64encode(raw).decode('ascii'), digest=sha256(raw).hexdigest())


def unpack(np, row):
    raw = b64decode(row['binary'], validate=True)
    _, _, _, _, p, d = row['plan']
    need(len(raw) == 1360*(1+4*(129 if d else 2)) and
         sha256(raw).hexdigest() == row['digest'], 'marker bytes')
    ids = np.frombuffer(raw, 'u1', count=1360)
    ns = np.frombuffer(raw, '<u4', offset=1360).reshape(1360, -1)
    need(np.all(ns[:, 1:] > ns[:, :-1]) and ns.min() == 0 and
         int(ns.max()) <= row['wall_ns'], 'clock')
    need(np.array_equal(np.bincount(ids), np.full(170, 8)), 'distribution')
    cta = ids.reshape(-1, 8//p)
    need(np.all(cta == cta[:, :1]), 'CTA')
    blocks = ns[np.argsort(ids, kind='stable')].reshape(170, 8, -1)
    need(np.all(blocks[:, :, -1].min(1) > blocks[:, :, 0].max(1)), 'concurrency')
    return ids, ns


def health(sample):
    need(sample['limit'] == 400 and 0 <= sample['C'] < 63 and
         type(sample['flags']) is int and not sample['flags'] & 232, 'health')


def timing(total, duration):
    need(type(duration) is int and 0 < duration < 150_000_000 and
         total+duration < 1_000_000_000, 'screen cap')
    return total+duration


def check_rows(np, rows, outputs, elapsed):
    """Strict replay of private rows. The caller must also audit the monitor."""
    need(type(elapsed) is int and 0 < elapsed < LIMIT, 'session')
    totals, last, seen = Counter(), 0, 0
    for r, want in zip(rows, order(), strict=True):
        kind, i, turn, pos, p, detail = want
        need(json.dumps(r['plan']) == json.dumps(want), 'physical order')
        need((r['kind'],r['requested']) == (kind,p), 'arm identity')
        need(r['seed'] == SEEDS[i] and r['output'] == outputs[kind, SEEDS[i]], 'output')
        need(r['placement'] == PLACED and r['placement']['eligible'] is True, 'placement')
        need((r['grid'], r['nt'], r['shared'], r['ops']) ==
             (170*p, 256//p, 82944//p, OPS[kind]), 'geometry')
        for side in ('pre','post'):
            health(r[side])
        wall = r['wall_ns']
        totals[kind] = timing(totals[kind], wall)
        start, pre, post = r['start_ns'], r['pre_ns'], r['post_ns']
        need(all(type(t) is int for t in (start, pre, post)) and
             last <= pre <= start < start+wall <= post <= elapsed, 'timeline')
        last = post
        unpack(np, r)
        seen += 1
    need(seen == 288, 'short receipt')
    return dict(totals)


def audit(np, out, front):
    """Check the archived monitor invariants and the rotation-specific controls."""
    need(out['context_seen'] is True and out['scope'] == 'rotation-v2, short synthetic only',
         'monitor')
    samples = out['samples']
    need(len(samples) > 12 and all(0 < b[0]-a[0] < 1500 for a, b in
         zip(samples, samples[1:])), 'sample spacing')
    for i, (_, z) in enumerate(samples):
        need(z['limit'] == 400 and 0 <= z['C'] < 65 and not z['flags'] & 232 and
             0 <= z['other_compute'] < .5 and 0 <= z['other_engines'] < 35 and
             z['new_mixed'] == 0, 'observer limits')
        if i < 12:
            need(z['util'] < 25 and z['W'] < 170 and z['C'] < 60, 'idle')
        if i >= 4:
            need(min(b['other_engines'] for _, b in samples[i-4:i+1]) < 15, 'desktop')
    for x in out['rechecks']:
        need(0 < x['sample'] < len(samples) and x['new_noncompute_rows'] > 0 and
             0 < x['wait_ns'] < 350_000_000, 'recheck')
        z = samples[x['sample']][1]
        for key, name in [('other_compute','compute'),('other_engines','valid_load')]:
            need(z[key] == round(max(x[name+'_before'],x[name+'_after']),4), 'recheck evidence')
    occ = [[n, {k:[1,2,4,m] for k in KINDS}] for n,m in ((81920,9),(82944,8))]
    need(out['occupancy_search'] == occ, 'different occupancy')
    def read(file, pin):
        buf = (front/file).read_bytes()
        need(sha256(buf).hexdigest() == pin, 'manifest')
        return json.loads(buf)['records']
    images = read('images.json','92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd')
    need(out['images'] == {k:images[k]['cubin_sha256'] for k in KINDS}, 'images')
    oracle = read('oracles.json','8e5c7843e970c0659cb7b16744aa7589349954c8b4c9a6ca1689d64815f9e632')
    outputs = {(x['kind'],x['seed']):x['outputs']['128'][0] for x in oracle}
    return check_rows(np, out['runs'], outputs, out['elapsed_ns'])


def replay(np, path, front, trial_sha):
    """Read a complete local receipt with an independently pinned patched runner."""
    with gzip.open(path,'rb') as z:
        header = json.loads(z.readline())
        need(not set(header).intersection(('runs','complete','simulation','error')) and
             header['host'] == sha256(Path(__file__).read_bytes()).hexdigest() and
             header['script'] == trial_sha and len(trial_sha) == 64, 'receipt header')
        header['runs'] = [json.loads(z.readline()) for _ in range(288)]
        footer = json.loads(z.readline())
        need(footer == dict(count=288,complete=True) and footer['complete'] is True and
             z.read(1) == b'', 'receipt footer')
    return audit(np,header,front)


def save(dest, out):
    # Write only after releasing the context. Avoid one giant JSON buffer.
    # A complete receipt requires a matching footer and exactly 288 rows.
    def lines():
        yield {k:v for k,v in out.items() if k not in ('runs','complete')}
        yield from out['runs']
        yield dict(complete=out['complete'], count=len(out['runs']))
    with dest.open('xb') as f, gzip.GzipFile(fileobj=f, filename='', mode='wb',
                                             compresslevel=3, mtime=0) as z:
        for row in lines():
            z.write(json.dumps(row, allow_nan=False, separators=(',',':')).encode()+b'\n')
    with gzip.open(dest, 'rb') as z:
        for actual, expected in zip(z, lines(), strict=True):
            need(json.loads(actual) == expected, 'receipt readback')


if __name__ == '__main__':
    if len(sys.argv) != 1:
        raise SystemExit('offline schedule only')
    preflight()
    print(json.dumps(order(), separators=(',',':')))
