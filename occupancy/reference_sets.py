"""Bind recorded subsets to the two regenerated synthetic manifests. Offline only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

FILES = {
    'ref0.bin':'0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39',
    'ref1.bin':'f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344',
    'r66/summary.json':'750bc234f0e33f624338a7721a486715a17d57b122f985aa400b264e53e9a514',
    'r70/fixtures70.json':'54de3ad02d948972b5385f2003881ca1483426d488ad8ad04ec1a7dca256c24a',
    'r73/fixed73.json':'cbaeef4aa65fc40c2d344ed1e8136cfa0bf7dee0f49c53e3c699b1f030010527',
    'r74/policy74.json':'34381ce6ec8c605c3d8da26239c39df353b6cf2240f468ddd639c82c44273a39',
    'r74/analysis74.json':'df737a7221464b9f1a76423a87efb350a12db511fa0154dda13c1ec27541c499'
}


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(root, name):
    data = (root/name).read_bytes()
    need(sha256(data).hexdigest() == FILES[name], 'digest mismatch for '+name)
    return json.loads(data) if name.endswith('.json') else data


def audit(root, folder):
    refs = [read(folder,'ref%d.bin'%i) for i in range(2)]
    first = read(root,'r66/summary.json')
    short = read(root,'r70/fixtures70.json')
    paired = read(root,'r73/fixed73.json')
    schedule = read(root,'r74/policy74.json')['periods']
    later = read(root,'r74/analysis74.json')
    taken = set()
    inputs = set()
    outputs = set()
    counts = {}

    def take(name, side, start, end):
        need(0 <= start < end <= 86080 and start%16 == end%16 == 0, 'extent')
        counts[name] = counts.get(name,0)+end-start
        for i in range(start,end,16):
            block = refs[side][68*i:68*(i+16)]
            for j in range(16):
                item = block[64*j:64*(j+1)]
                taken.add((side,i+j))
                inputs.add(item[:32])
                outputs.add(item[32:])
            yield block

    # R66 duration consumes the second file first. Its frame context is
    # different. Use rebuild66.py and rebuild66.cjs for the actual replay.
    n = first['receipts']['matched_shot_pairs']
    need(first['mode']=='duration' and n<=86080, 'unexpected R66 range')
    for _ in take('R66 duration',1,0,n):
        pass
    pages = list(take('R70',0,0,400))
    need([v.hex() for v in pages]==short['rows'] and
         [sha256(v).hexdigest() for v in pages]==short['pages'], 'R70 fixture')
    for i in range(2):
        data = b''.join(take('R73',i,81920,82448))
        need(data.hex()==paired['pages'][i], 'R73 fixture')
    for mode in ('pilot','duration'):
        left = later[mode]['shots']
        receipt = sha256()
        for side,a,b in schedule[mode]:
            if not left:
                break
            end = min(a+left,b)
            for block in take('R74 '+mode,side,a,end):
                for j in range(16):
                    pair = block[64*j:64*(j+1)]
                    receipt.update(pair+pair[32:])
                receipt.update(block[-64:-32]*2+block[-32:]*2)
            left -= end-a
        need(left==0 and receipt.hexdigest()==later[mode]['record'], 'R74 receipt')
    total = sum(counts.values())
    need(len(taken)==len(inputs)==len(outputs)==total, 'reused position, input or output')
    return dict(unique_by_record=counts, distinct_each=total, device_pass=None)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('refs', type=Path)
    a = p.parse_args()
    print(json.dumps(audit(a.root,a.refs),sort_keys=True))
