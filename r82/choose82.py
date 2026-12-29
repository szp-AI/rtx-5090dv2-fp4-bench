"""Freeze and replay the full traversal catalog; choose matched contrasts, not speed claims."""
from collections import Counter,defaultdict
from pathlib import Path
import json,gzip,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import search82 as s, chains82 as a, registers82 as t
from tile82 import HERE,need,enc,digest
DATA='paths82.json.gz'
REPORT='selection82.json'
def hist(values):
    return sorted([key,n] for key,n in Counter(values).items())
def signature(q):
    return (q['regs'],q['other'],q['adj'][0],q['renames'],q['gap'],q['maxgap'],
            q['short'],q['dev'],q['sq'],q['below8'],q['first'],q['hints'][0],*q['hints'][2:])
def contrast(sub):
    # Same A adjacency, dependency summaries, loop length, register count,
    # shortest full-instruction spacing, and non-B reuse totals.
    groups=defaultdict(list)
    for q in sub:groups[signature(q)].append(q)
    pairs=[]
    for row in groups.values():
        lo=min(row,key=lambda q:(q['adj'][1],q['hints'][1],q['i']))
        hi=min(row,key=lambda q:(-q['adj'][1],-q['hints'][1],q['i']))
        swing=hi['adj'][1]-lo['adj'][1]
        if swing>0 and lo['body']!=hi['body']:
            pairs.append(((-swing,lo['short'],lo['sq'],lo['other'],lo['hints'][1],-hi['hints'][1],lo['i'],hi['i']),lo,hi))
    need(pairs,'no distinct pair')
    _,lo,hi=min(pairs,key=lambda p:p[0])
    return lo,hi
def baseline(r,cat,trace):
    choices=[]
    for i,q in enumerate(cat):
        if q['case'][0]==r and q['case'][2:]==[32,3,'-O1'] and trace[i]['shortest']==8:
            w=trace[i]
            choices.append(((-w['adjacent'][1],q['loop']['count'],q['registers'],i),i))
    return min(choices)[1]
def summarize(rows,cat,trace):
    need(len(rows)==s.COUNT and [q['i'] for q in rows]==list(range(s.COUNT)),'path count')
    seen=set();answer={};groups=[]
    for r in (2,4):
        sub=[q for q in rows if q['r']==r]
        need(len(sub)==840 and len({q['src'] for q in sub})==840,'source count')
        groups.append(dict(rows=r,paths=len(sub),bins=len({q['cubin'] for q in sub}),
            bodies=len({q['body'] for q in sub}),registers=hist(q['regs'] for q in sub),
            other=hist(q['other'] for q in sub),short=hist(q['short'] for q in sub),
            gaps=hist(q['gap'] for q in sub),dev=hist(q['dev'] for q in sub),
            adjA=hist(q['adj'][0] for q in sub),adjB=hist(q['adj'][1] for q in sub),
            hintsB=hist(q['hints'][1] for q in sub),rename=hist(q['renames'] for q in sub)))
        lo,hi=contrast(sub)
        for k,q in zip('lh',(lo,hi)):
            need(q['regs']==80,'budget')
            answer['m'+str(r)+k]=dict(family='path',query=q)
            seen.add(q['body'])
        i=baseline(r,cat,trace)
        q=cat[i]
        seen.add(q['body'])
        answer['m'+str(r)+'e']=dict(family='base',query=dict(i=i,src=q['unit_sha256'],
            cubin=q['cubin_sha256'],regs=q['registers'],r=r,body=q['body'],code=q['count'],
            route=[y*(8//r)+x for y,x in s.b.seq(r,q['case'][1])],**s.metrics(trace[i],q['loop'])))
    need(len(seen)==6,'duplicate shortlisted body')
    return dict(groups=groups,arms=answer,permutations_each=40320,label_factor=48,total=len(rows),
        distinct_loops=len({q['body'] for q in rows}),distinct_images=len({q['cubin'] for q in rows}),
        distinct_including_base=len({q['body'] for q in rows}|{q['body'] for q in cat}),
        sites=sum(256+q['other'] for q in rows),matrix_sites=256*len(rows),
        chains=8*len(rows),device=False)
def review(data):
    base=a.check()
    need(enc(base)==(HERE/'flow82.json').read_bytes().strip(),'base')
    items=s.space()
    rows=[s.validate(i,record,items) for i,record in enumerate(data)]
    report=summarize(rows,t.catalog(),base['trace'])
    report.update(file=digest((HERE/DATA).read_bytes()),catalog=base['catalog'])
    return report
def put(name,raw):
    path=HERE/name
    if not path.exists():
        with path.open('xb') as f:f.write(raw)
    need(path.read_bytes()==raw,'frozen '+name)
def process(scratch=None):
    if scratch is not None:
        y=[]
        for i in range(0,s.COUNT,s.BATCH):
            block=s.read(s.part(scratch,i))
            need(len(block)==s.BATCH,'block')
            y.extend(block)
        if not (HERE/DATA).exists():put(DATA,gzip.compress(enc(y),compresslevel=6,mtime=0))
    data=s.read(HERE/DATA)
    if scratch is not None:need(y==data,'different toolchain output')
    report=review(data)
    if scratch is not None:put(REPORT,enc(report)+b'\n')
    need((HERE/REPORT).read_bytes()==enc(report)+b'\n','report')
    return report
def picks():
    report=json.loads((HERE/REPORT).read_bytes())
    cat=t.catalog();data=s.read(HERE/DATA);x=t.read()
    out={}
    for name,val in report['arms'].items():
        k=val['query'];i=k['i']
        if val['family']=='base':q,body,p=cat[i],x[i],None
        else:q,body=data[i];p=k['route']
        need(digest(s.b.source(q['case'],p).encode('ascii'))==k['src']==q['unit_sha256']
            and q['cubin_sha256']==k['cubin'] and q['body']==k['body'],'selected image')
        t.decode(q,body);a.loops(q,body)
        out[name]=(q,body,p)
    return out
def compile_picks(folder):
    chosen=picks()
    qs,blobs,ops=s.b.build(folder,[q['case'] for q,x,p in chosen.values()],[p for q,x,p in chosen.values()])
    out={}
    for (name,(q,x,_)),q2,blob,inst in zip(chosen.items(),qs,blobs,ops,strict=True):
        need(q==q2 and t.trace(q,inst)==x,'selected compiler replay')
        out[name]=blob
    return out
if __name__=='__main__':
    if sys.argv[1:]==['--verify']:d=process()
    elif sys.argv[1:2]==['--collect'] and len(sys.argv)==3:d=process(Path(sys.argv[2]))
    elif sys.argv[1:2]==['--rebuild'] and len(sys.argv)==3:
        print('Independently rebuilt',len(compile_picks(Path(sys.argv[2]))),'images')
        raise SystemExit
    else:raise ValueError('mode')
    print(d['total'],'traversals',d['distinct_loops'],'loops',d['sites'],'sites',
        d['chains'],'chains and',len(picks()),'candidate images')
