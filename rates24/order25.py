"""Check selected offline controls against weave. Only change the long branch."""
import argparse
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import flow
from flow import check


def orders():
    base=list(range(24))
    for n in (1,2,4,5,6):
        yield 'rot'+str(n),base[n*3:]+base[:n*3]
    yield 'cols',[3*k+p for k in (0,4,1,5,2,6,3,7) for p in range(3)]
    for name,seq in [('part1','01432567'),('part2','04152637')]:
        idx=base.copy()
        idx[2::3]=[3*int(k)+2 for k in seq]
        yield name,idx
    for name,pairs in [('near1',[(7,8)]),('near2',[(4,5),(9,12)])]:
        idx=base.copy()
        for i,j in pairs:
            idx[i],idx[j]=idx[j],idx[i]
        yield name,idx


def change(unit,indices):
    m=re.search(r'(for\(unsigned k=0;[^\n]+\n)((?: +op\(d\[\d+\].*\n){24})',unit)
    check(m and sorted(indices)==list(range(24)),'expected loop permutation')
    lines=m[2].splitlines(True)
    check([int(re.search(r'd\[(\d+)\]',s)[1]) for s in lines]==
          [8*p+k for k in range(8) for p in range(3)],'expected W')
    return unit[:m.start(2)]+''.join(lines[i] for i in indices)+unit[m.end(2):]


def signatures(lines):
    # Use the first thread's actual output coordinates. Compare with the
    # independently sliced stores in reverse.cjs before forming any classes.
    import trace25 as tr
    f=tr.Trace(tr.np.arange(32,dtype='uint64'),64,True)
    f.paths(tr.decode(lines))
    by_pc={}
    for out,h,hist in f.store:
        if h==0:
            pos=int(out[0])//4
            p=pos//8192
            r=pos//1024%2
            c=pos%64//8
            for pc,*_ in hist:
                by_pc[pc]=(p,r,c)
    slots=sorted(by_pc)
    points=[by_pc[pc] for pc in slots]
    fields=[lines[pc].split(', ') for pc in slots]
    cd=[[int(a[3][1:]),int(a[0].split(' R')[1])] for a in fields]
    distances=[]
    for i,pt in enumerate(points):
        distances.append(next(d for d in range(1,385) if points[i-d]==pt))
    return dict(slot=slots,distance=distances,panel=[p for p,r,c in points],
                row=[2*p+r for p,r,c in points],column=[4*p+c for p,r,c in points],
                scale_hint=[int(a[5].endswith('.reuse')) for a in fields],
                cd=cd,move=[int(c!=d) for c,d in cd])


def classes(vectors):
    out={}
    for key in vectors['cols']:
        groups={}
        for label,v in vectors.items():
            check(len(v[key])==384,'vector size')
            groups.setdefault(json.dumps(v[key]),[]).append(label)
        out[key]=list(groups.values())
    return out


def run(root,nv,baseline):
    check(baseline['device_run'] is False and baseline['qualification'] is None,'offline only')
    expected=flow.node('index_check.cjs')['sha256']['even']
    check(expected==baseline['normalized_routes_sha256'],'route digest')
    transforms={name:(lambda unit,i=idx: change(unit,i)) for name,idx in orders()}
    (_,images,code),=flow.builds(root,nv,transforms)
    result={}
    vectors={}
    backward=flow.node('reverse.cjs',code)
    for name,lines in code.items():
        row=images[name]
        check([row[k] for k in ('reg','slots','mma','chains')]==[214,392,384,24],'resource match')
        profile=backward[name].pop('profile')
        vectors[name]=signatures(lines)
        check(vectors[name]==backward[name].pop('signatures'),'instruction sequence mismatch')
        for block in (64,128,256):
            for carry in (False,True):
                out=flow.verify(lines,backward[name],None,expected,block,carry)
                check(profile==out,'profile disagreement')
        gaps=row.pop('gaps')
        check(sum(n for g,n in gaps if g<=4)==sum(p['short_edges'] for p in profile['panels'])
              and max(g for g,n in gaps)==max(p['longest'] for p in profile['panels']),
              'fragment vs register gap counts')
        result[name]=dict(**row,**profile,gap_range=[gaps[0][0],gaps[-1][0]],
                          gap_histogram_sha256=flow.sha256(json.dumps(gaps).encode()).hexdigest())
    w=baseline['images']['baseline']['weave']
    check(result['cols']['image']==w['image'] and result['cols']['source']!=w['source'],
          'duplicate compilation control')
    check(len({x['image'] for x in images.values()})==len(transforms),'unexpected duplicates')
    return dict(device_run=False,qualification=None,normalized_routes_sha256=expected,
                equal_384_position_sequences=classes(vectors),variants=result)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('tools',type=Path)
    cli.add_argument('--check',type=Path)
    a=cli.parse_args()
    check(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    data=run(a.root.resolve(),a.tools.resolve(),json.loads((HERE/'flow.json').read_bytes()))
    if a.check:
        check(data==json.loads(a.check.read_bytes()),'mismatch')
        print('Matched ten offline order controls including one duplicate of W.')
    else:
        print(json.dumps(data,indent=2))
