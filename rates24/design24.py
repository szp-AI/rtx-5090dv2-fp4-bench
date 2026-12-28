"""Static design only. No acquisition entry point or authorization to run."""
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
import argparse
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import layout24 as layout
from layout24 import need

COMPILED='df112dfe445abf8c525a7fcd2f206691bf9a22b28e3d3fb87fc73eec474908e3'
ORACLE='1ab3e9df1fef90f9db8d6521b7bdf9365a4001c04ed977952f5398312fa163b8'
JOINT='cbcd6b67f0713452d60bfd02b034598aa949985854ca36a0e9938e6e7dfdc466'
R61='acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96'
LABELS=('R4','W4','R2','W2','R8','W8')
ORDERS=('row','weave')


def read(path,h):
    raw=path.read_bytes()
    need(sha256(raw).hexdigest()==h,'changed '+path.name)
    return raw


def choices(root):
    d=json.loads(read(HERE/'compiled.json',COMPILED))
    oracle=json.loads(read(HERE/'oracle.json',ORACLE))
    need(d['device_run'] is oracle['device_run'] is False and
         d['qualification'] is oracle['device_result'] is None,'scope')
    q=json.loads(read(root/'r61/host.json',R61))['arms']['q0']
    result={'q0':dict(image=q['image'],grid=q['grid'],nt=q['nt'],reg=q['reg'],expected=3)}
    for tag in LABELS:
        order=ORDERS[int(tag[0]=='W')]
        num=int(tag[1])
        case=['even',order,16]
        r,=[row for row in d['rows'] if row['case']==case]
        need(sha256(layout.source(layout.prefix(root),*case).encode()).hexdigest()==r['source'],
             'source binding')
        need([r[k] for k in ['reg','mma','slots','padding','chains','ab']]==[214,384,392,2,24,24]
             and r['stack_stores_loads_barriers']==[0,0,0,0],'matched resources')
        need(r['register_only_block_bounds']==[4,2,1] and
             r['gaps'][0][0]==(12 if order=='row' else 3),'spacing')
        result[tag]=dict(image=r['image'],grid=1360//num,nt=num*32,reg=r['reg'],expected=8//num)
    need(sorted(Counter(row['image'] for row in result.values()).values())==[1,3,3],
         'two images and control')
    return result


def design(root):
    folder=root/'shape-order'
    read(folder/'joint.py',JOINT)
    sys.path.insert(0,str(folder))
    import joint
    need(Path(joint.__file__).resolve()==folder/'joint.py','schedule module')
    names=dict(zip(joint.TAGS,LABELS,strict=True),q0='q0')
    rows=[(phase,i,d,names[k],n) for phase,i,d,k,n in joint.design()]
    scores=[j for j,x in enumerate(rows) if x[0]=='score']
    tags=('q0',*LABELS)
    need(len(rows)==1454 and len(scores)==672 and
         all(x[4]==1 for x in rows),'scope')
    for d in range(2):
        points=[j for j in scores if rows[j][2]==d and rows[j][1]>=2]
        need(Counter(tuple(row[3] for row in rows[j-2:j+1]) for j in points)
             ==Counter(product(tags,tags,LABELS)),'history coverage')
        slots=Counter(((j-14)%90,rows[j][3]) for j in points if rows[j][1]>=3)
        need(len(slots)==42*6 and set(slots.values())=={1},'positions')
        for i in range(1,9):
            layer=[rows[j][3] for j in scores if rows[j][1:3]==(i,d)]
            need(Counter(layer)==Counter(dict.fromkeys(LABELS,7)),'within input coverage')
    return rows


def summary(root):
    arms=choices(root)
    plan=design(root)
    return dict(device_run=False,qualification=None,arms=arms,oracle=ORACLE,
                plan_sha256=sha256(json.dumps(plan,separators=(',',':')).encode()).hexdigest(),
                planned_launches=len(plan),planned_words=layout.WORDS*len(plan),
                counts=dict(Counter(row[0] for row in plan)),
                scored_per_arm_per_direction_main=42)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--dump',action='store_true')
    cli.add_argument('--check',type=Path)
    args=cli.parse_args()
    root=args.root.resolve()
    record=summary(root)
    if args.check:
        need(record==json.loads(args.check.read_bytes()),'static plan mismatch')
    print(json.dumps(design(root) if args.dump else record,indent=None if args.dump else 2))
