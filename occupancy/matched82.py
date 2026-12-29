"""Offline R82 operand contrasts. No device launches or qualifying scores."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys
import json
import subprocess

INDEX = '9811f531c3bcf55bcc598275cff0cb149de147f17198dfa851412577a1677c3f'
IDS = [0,2,10,21,23]


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def seal(root):
    data = (root/'SHA256SUMS').read_bytes()
    need(sha256(data).hexdigest()==INDEX, 'unknown release')
    for line in data.decode().splitlines():
        h,name = line.split('  ')
        need(Path(name).name==name and not (root/name).is_symlink() and
             sha256((root/name).read_bytes()).hexdigest()==h,'changed '+name)


def design():
    # Six abstract input labels. Mirror each six-arm row within the input.
    arms = ['q0',*IDS]
    result = []
    for x in range(6):
        order = [0,1,5,2,4,3]
        rows = [[arms[(k+r+x)%6] for k in order] for r in (0,1,2,5,4,3)]
        need(all(a==b[::-1] for a,b in zip(rows,rows[::-1])), 'mirror')
        need(all(set(col)==set(arms) for col in zip(*rows)), 'absolute slots')
        adj = Counter((a,b) for row in rows for a,b in zip(row,row[1:]))
        need(len(adj)==30 and set(adj.values())=={1}, 'adjacency')
        result.append(rows)
    return result


def changes(a,b):
    # Compare all recorded instruction positions, including non-matrix sites.
    if len(a)!=len(b):
        return None
    out=[]
    for k,(x,y) in enumerate(zip(a,b)):
        if x==y:
            continue
        if len(x)!=7 or len(y)!=7 or x[:2]!=y[:2] or x[3:]!=y[3:]:
            return None
        out.append((k,x[2],y[2]))
    return tuple(out)


def scan(data):
    low,high = {},{}
    for i,(q,body) in enumerate(data):
        if q['case']!=data[0][0]['case'] or q['registers']!=80 or q['loop']!=data[0][0]['loop']:
            continue
        for ref,out in [(0,low),(21,high)]:
            delta=changes(data[ref][1],body)
            if delta:
                out.setdefault(delta,i)
    common = low.keys() & high.keys()
    need(len(common)==1,'expected one shared edit pattern')
    edit = common.pop()
    need([low[edit],high[edit]]==[2,23] and len(edit)==64,'changed partners')
    need(Counter((a,b) for _,a,b in edit)==Counter({(16,20):32,(20,16):32}),'swap')
    need(len(changes(data[0][1],data[10][1]))==128,'extended contrast')
    counts=[]
    for i in IDS:
        q,body=data[i]
        positions={}
        for j,v in enumerate(x for x in body if len(x)==7):
            positions.setdefault(v[2],[]).append(j)
        gaps=[b-a for p in positions.values() for a,b in zip(p,p[1:]+[p[0]+256])]
        need(len(gaps)==256 and sum(gaps)==1024,'loop wrap')
        counts.append([i,sum(bool(x[6]&4) for x in body if len(x)==7),gaps.count(1),gaps.count(4)])
    return dict(patterns=[len(low),len(high),1],edits=edit,stats=counts)


def run(folder,tools):
    seal(folder)
    sys.path.insert(0,str(folder))
    import choose82 as c
    data=c.s.read(folder/'paths82.json.gz')
    report=scan(data)
    schedule=design()
    other=json.loads(subprocess.check_output(['node',Path(__file__).with_suffix('.cjs'),folder],timeout=60))
    need(json.loads(json.dumps([report,schedule]))==other,'independent audit disagrees')
    # Verify source generation, text digests, dependency closure and resources.
    items=c.s.space()
    selected=[]
    for i in IDS:
        ref=c.s.validate(i,data[i],items)
        q=data[i][0]
        need(ref['regs']==80 and q['loads']==q['stores']==q['stack']==0,'resources')
        selected.append(dict(index=i,route=ref['route'],src=ref['src'],cubin=ref['cubin'],loop=ref['body']))
    if tools is not None:
        # Use the original isolated Windows host compiler. Never load an image.
        qs,blobs,ops=c.s.b.build(tools,[data[i][0]['case'] for i in IDS],
                                 [items[i][1] for i in IDS])
        for i,q,blob,inst in zip(IDS,qs,blobs,ops,strict=True):
            need(q==data[i][0] and c.t.trace(q,inst)==data[i][1] and
                 sha256(blob).hexdigest()==q['cubin_sha256'],'recompile differs')
    return dict(device_pass=None,local_rebuild=tools is not None,
                matches=report['patterns'],stats=report['stats'],selected=selected,
                optional_order=schedule)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--rebuild',type=Path,help='R60 Windows compiler directory, offline only')
    args=p.parse_args()
    print(json.dumps(run(args.folder,args.rebuild),indent=2))
