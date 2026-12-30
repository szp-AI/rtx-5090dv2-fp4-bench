"""Feed eight finite-capacity counterexamples through the frozen host validators.
Uses a trusted local checkout of the R110 tree. Synthetic output only.
"""
from pathlib import Path
import base64,gzip,json,struct,sys,zlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from marked_clock import digest,enc,MASS,UNIT,GRID,audit,compare_r110,require
INDEX='e610fd74e7810b2a6472c292ac52646546b9e97f727996a4b6e12f2a7943841c'

def parent(folder):
    d=Path(folder).resolve()
    raw=(d/'SHA256SUMS').read_bytes()
    require(d.name=='r110' and digest(raw)==INDEX,'pinned host tests')
    for line in raw.decode('ascii').splitlines():
        h,k=line.split('  ')
        f=d/k
        require(k==Path(k).name and f.is_file() and not f.is_symlink() and digest(f.read_bytes())==h,'file')
    sys.path.insert(0,str(d))
    import test110
    return test110

def inputs(q):
    data,_=q.t.make()
    pattern={}
    for tag,n in [('t2',804),('b2',768)]:
        samples=[s for s in data['profiles'] if s['tag']==tag and len(s['grid'])==n+2]
        for s,kind in zip(samples[:4],['split','one_point','vary','none'],strict=True):
            i=s['ordinal'];row=data['rows'][i]
            d=row['markers']
            role,parts=q.rec.decode(d,2)
            counts=[int(v[3]) for v in s['grid']]
            require(sum(counts)==MASS,'mass')
            extent=161 if kind=='none' else 160
            jobs=1+sum(counts[16:16+extent])//UNIT
            distance={'one_point':0,'vary':-32000}.get(kind,32000)
            a=15*GRID+distance;b=175*GRID-distance
            for k in range(jobs):
                x=parts[k]
                parts[k]=(x[0],a,b,x[3],x[4],2*a,2*b,x[7])
            buf=b''.join(struct.pack('<8I',*row) for row in parts)
            payload=role+b''.join(buf[k::32] for k in range(32))
            row['markers']=dict(d,sha=digest(payload),data=base64.b64encode(zlib.compress(payload)).decode())
            pattern[i]=(kind,n)
    require(len(pattern)==8,'coverage')
    return data,pattern

def exercise(q):
    data,pattern=inputs(q)
    legacy=q.span.base.check(data)
    blob=gzip.compress(enc(dict(data,fixture=True)),compresslevel=2,mtime=0)
    legacy['sha256']=digest(blob)
    revised=q.span.screened(data,legacy)
    result=q.m.process(blob,data,legacy,revised)
    obj=dict(fixture=True,source=base64.b64encode(blob).decode(),legacy=legacy,
             revised=revised,result=result,small=q.examples())
    answer=audit(blob,obj,True)
    compare_r110(answer,result)
    require([answer[k] for k in ('events','pm_unchanged','previous','joint_possible',
        'fixed_map_eligible','undecided')]==[296,90,48,46,40,0],'exposure')
    tests=json.loads((HERE/'clock_cases.json').read_bytes())['synthetic']
    for a in answer['marked']:
        if a['ordinal'] not in pattern:continue
        mode,n=pattern[a['ordinal']]
        match,=[x for x in tests if x['mode']==mode and x['n']==n]
        require(all(match[k]==a[k] for k in ('inner','outer','relaxation','joint_possible',
            'fixed_map_eligible','withhold')),'same construction')
    try:audit(blob,obj,False)
    except ValueError:pass
    else:raise ValueError('fixture promoted')
    try:q.m.verify(blob)
    except ValueError:pass
    else:raise ValueError('parent promoted')
    return obj,answer

if __name__=='__main__':
    require(len(sys.argv)==3 and sys.argv[1] in ('--pipe','--verify'),'arguments')
    record,out=exercise(parent(sys.argv[2]))
    if sys.argv[1]=='--pipe':print(enc(record).decode())
    else:print('Fixture only',out['events'],out['pm_unchanged'],out['joint_possible'],out['fixed_map_eligible'])
