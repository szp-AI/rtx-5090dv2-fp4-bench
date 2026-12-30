"""R87 offline three-predecessor sensitivity test. No device code or logs."""
import json
from hashlib import sha256
from itertools import permutations
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay87
from swap87 import TAGS, OFFSET, need


def schedule(mode):
    tail = [1, 2, 3]
    blocks = {}
    for i, order in enumerate(permutations(range(3))):
        for rank, h in enumerate(order):
            step = 1 + 2*((i+h) % 4)
            if mode == 'negative':
                step = -step
            ring = [(i+3*h+step*j) % 8 for j in range(8)]
            offsets = list(OFFSET)
            if mode == 'swap':
                offsets[1], offsets[5] = offsets[5], offsets[1]
            group = []
            for r in range(8):
                for c, z in enumerate(offsets):
                    t = ring[(r+z) % 8]
                    group.append((i, r, c, t, (i, tuple(tail[-3:])), ring[(r+6) % 8], rank))
                    tail.append(t)
            blocks[i, h] = group
    return blocks


def focus(blocks):
    return [v for i in range(6) for v in blocks[i, 2]]


def freeze(series):
    # At construction only, give the first occurrence of a key priority.
    # Scoring has access to (input, three previous labels) alone for its bias.
    table = {}
    for _, _, _, t, key, row_label, _ in series:
        table.setdefault(key, 500000 - 750000*((row_label == 7)+(t == 7)))
    return table


def fixture(series, table):
    out = []
    for i, r, c, t, key, _, rank in series:
        wall = 30500000 + table.get(key, 0)
        out.append(dict(index=i+3, slot=8*r+c, phase='plain', tag=TAGS[t],
                        row=r, column=c, rank=rank, wall_ns=wall,
                        inside_ns=wall-10000, event_ns=wall-20000))
    return out


def reconstruct(a, b, ya, yb):
    # Twice the time difference for the pair exchanged in each row.
    edges = {}
    for r in range(8):
        j, k = 8*r+1, 8*r+5
        u, v = a[j][3], a[k][3]
        need((u, v) == (b[k][3], b[j][3]) and u != v, 'exchange')
        need(a[j][4] == b[j][4] and a[k][4] == b[k][4], 'prefix')
        edges[u] = (v, (ya[j]-yb[j])-(ya[k]-yb[k]))
    vertex, potential = 0, {0: 0}
    for _ in range(7):
        nxt, diff = edges[vertex]
        need(nxt not in potential, 'short cycle')
        potential[nxt] = potential[vertex] - diff
        vertex = nxt
    last, diff = edges[vertex]
    need(last == 0 and potential[vertex] == diff, 'closure')
    return [potential[j] for j in range(8)]


def signals(group, table, d, phase):
    values = []
    for i, r, c, t, key, _, rank in group:
        baseline = 30500000 + 557*r*c + 3487*i + 31*rank
        drift = phase*(228000 + 14000*r)
        values.append(baseline + table.get(key, 0) + drift + d[t])
    return values


def fourth(blocks):
    prior = [0, 1, 2, 3]
    result = {}
    for key, group in blocks.items():
        result[key] = []
        for rec in group:
            bias = 650000 if prior[-4] in (4, 7) else -650000
            result[key].append(30500000 + bias)
            prior.append(rec[3])
    return result


def run(source, root):
    pins = dict(replay87.PIN)
    pins['stress87.py'] = '7ff43514fcd1a73904244aece618e4cfb990c47ffdad184ba40ca49cf31fd6aa'
    for name, checksum in pins.items():
        content = (source/name).read_bytes()
        need(sha256(content).hexdigest() == checksum, 'version '+name)
        (root/name).write_bytes(content)
    sys.path.insert(0, str(root))
    import stress87 as stress
    import score87 as score
    original, negative, change = map(schedule, ('original', 'negative', 'swap'))
    f, r = focus(original), focus(negative)
    need([TAGS[x[3]] for x in f] == [v['tag'] for v in stress.design(OFFSET)[2]], 'original')
    first, union = freeze(f), freeze(f+r)
    need((len(first), len(union), len(set(first) & set(freeze(r)))) == (330,654,7), 'support')
    tests = [fixture(order, table) for table in (first, union) for order in (f, r)]
    py = [score.check(rows) for rows in tests]
    js = subprocess.check_output(['node', '-e', replay87.NODE, root/'score87.cjs'],
                                 input=json.dumps(tests).encode(), timeout=60)
    need(py == json.loads(js), 'published checks')
    summary = []
    for rows, result in zip(tests, py):
        ratios = [stress.raw(rows, 'm4e', b, clock) for b in TAGS[:2] for clock in score.CLOCKS]
        stats = [block[t]['m4e_'+b] for block in result['blocks']
                 for b in TAGS[:2] for t in score.CLOCKS]
        summary.append([all(x[0] for x in ratios), len(result['passing']['m4e']),
                        min(x[0] for x in stats), min(min(x[1:3]) for x in stats),
                        [str(x[1]) for x in ratios]])
    need([v[:2] for v in summary] == [[True,6],[False,0],[True,6],[True,6]], 'screen')
    need(summary[0][2:4] == [750000]*2, 'initial')
    trials = 0
    for key, base in original.items():
        other = change[key]
        for shifts in ([0]*8, [0, 0, 17000, -12000, 11000, 8000, 9000, -900000]):
            ya, yb = signals(base, union, shifts, 0), signals(other, union, shifts, 1)
            twice = reconstruct(base, other, ya, yb)
            need(twice == [2*x for x in shifts], 'recovery')
            trials += 1
    a, b = fourth(original), fourth(change)
    gaps = []
    for i in range(6):
        k = i, 1
        z = reconstruct(original[k], change[k], a[k], b[k])
        gaps.append([(z[t]-z[4])//2 for t in (0, 1)])
    need(gaps == [[n*650000, 650000] for n in [1, 2, 1, 0, 1, 2]], 'lag four')
    totals = [sum(ns for i in range(6) for rec, ns in zip(original[i,1],a[i,1])
                  if rec[3] == t) for t in (0, 1, 4)]
    need(totals == [1456200000,1447100000,1439300000], 'raw lag four totals')
    check = subprocess.check_output(['node', HERE/'triple87.cjs'],
                                    input=json.dumps([tests, gaps]).encode(), timeout=45)
    need(json.loads(check) == [4, 288, 36, 1008] and trials == 36, 'independent replay')
    return dict(device_run=False, synthetic_screens=summary, matched_slots=288,
                paired_contrasts=1008, lag4_ns=gaps)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run(Path(sys.argv[1]), Path(tmp).resolve())))
