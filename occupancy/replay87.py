"""Replay both published R87 scoring functions on generated timings only."""
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import swap87 as audit

PIN = {
    'certificate87.json': audit.CERT,
    'proof87.py': 'f98fef6e611ca2e2cbc8c6d926f1394fec320281aba08cedd76742b329d06723',
    'score87.py': '63b1f1429ab8d568286d93fb4a80bdb3f7069daeb14f3cfbaad7130960304418',
    'score87.cjs': '4c7cca2bc0c7bb04377d9245bec4fefe791c4deed17b11195779b5693bd3c6d9',
}
NODE = """const score=require(process.argv[1]);
score.exact();
const groups=JSON.parse(require('node:fs').readFileSync(0));
process.stdout.write(JSON.stringify(groups.map(g=>score.check(g))));
"""


def fixture(plain, width, delays):
    out = []
    for idx, w, q in plain:
        if w != width:
            continue
        for j, t in enumerate(q):
            shared = (j*123457 + 5000*audit.WIDTHS.index(w)) % 900001 - 450000
            nuisance = (idx-2)*(8*q[j-2]+q[j-1])*2000 if j >= 2 else 0
            ns = 30600000 + shared + nuisance - delays[t]
            out.append(dict(index=idx, slot=j, phase='plain', tag=audit.TAGS[t],
                            wall_ns=ns, inside_ns=ns-20000, event_ns=ns-30000))
    return out


def replay(root, dest):
    for name, digest in PIN.items():
        raw = (root / name).read_bytes()
        audit.need(sha256(raw).hexdigest() == digest, 'wrong source '+name)
        (dest / name).write_bytes(raw)
    sys.path.insert(0, str(dest))
    import score87
    records = audit.run(dest/'certificate87.json')
    proposal = records['alternative']
    delays = [[0]*8] + [[900000*int(t == a) for t in range(8)] for a in range(2, 8)]
    data = [fixture(records[name]['plain'], w, d) for name in ('alternative', 'original')
            for d in delays for w in audit.WIDTHS]
    py = [score87.check(g) for g in data]
    js = subprocess.check_output(['node', '-e', NODE, dest/'score87.cjs'],
                                 input=json.dumps(data).encode(), timeout=90)
    audit.need(py == json.loads(js), 'R87 scorers disagree')
    count = 0
    for trial, d in enumerate(delays):
        for width, arm, pairs in proposal['pairs']:
            tables = py[3*trial+audit.WIDTHS.index(width)]['blocks']
            for b, swaps in enumerate(pairs):
                key = audit.TAGS[arm]+'_'+audit.TAGS[b]
                for i, j in swaps:
                    for clock in score87.CLOCKS:
                        left, right = (tables[k][clock][key] for k in (i, j))
                        # Min on one side pairs with max on the other.
                        for k, m in enumerate((0, 3, 4, 1, 2)):
                            error = left[k] + right[m] - 2*(d[arm]-d[b])
                            audit.need(error in (-1, 0), 'reciprocal bound')
                            count += 1
    audit.need(count == 7560, 'checks')
    hits = {}
    for name, start in [('alternative', 0), ('original', 21)]:
        audit.need(not any(x['eligible'] for x in py[start:start+3]), 'tie')
        hits[name] = [[len(py[start+3*(a-1)+h]['passing'][audit.TAGS[a]]) for a in range(2, 8)]
                      for h in range(3)]
    audit.need(hits['alternative'] == [[4,4,6,6,5,5]]+[[6]*6]*2, 'alternative')
    audit.need(hits['original'] == [[6,5,5,5,5,6]]+[[6]*6]*2, 'original')
    return dict(device_run=False, paired_sums=count, simulated_hits=hits)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(replay(Path(sys.argv[1]), Path(folder).resolve())))
