"""Retain just the relative main loop and its output register list.
Recompile to reproduce. No GPU image or memory values are stored.
"""
from pathlib import Path
import sys,json,gzip,copy
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import chains as c,wide as w
from wide import canonical,digest,need
def extract(record,ops):
    start,end=[record['loops'][0][k] for k in ('start','end')]
    return dict(body=[ops[k] for k in range(start,end+16,16)],
          sources=[c.register(s.rsplit(', ',1)[1]) for k,s in ops.items() if k>end and s.startswith('STG.')])
def restore(rec,v):
    l=rec['loops'][0]
    need(len(v['body'])==l['count'] and len(v['sources'])==rec['stores_out'],'excerpt sizes')
    ops={l['start']+16*k:s for k,s in enumerate(v['body'])}
    for j,x in enumerate(v['sources']):
        need(type(x) is int and 0<=x<rec['registers'],'result register')
        ops[l['end']+16*(j+1)]='STG.E omitted, R'+str(x)
    return ops
def label(q):return 'q0' if q['case']==['q0'] else c.name(q['case'])
def records():
    cases=[['q0']]+c.chosen()
    return {label(q):q for q in c.inventory() if q['case'] in cases}
def collect(folder):
    q,_,ops=w.compile_set(folder,[['q0']]+c.chosen())
    need({label(item):item for item in q}==records(),'rebuild')
    return {label(item):extract(item,rows) for item,rows in zip(q,ops,strict=True)}
def replay(v):
    data=records()
    need(set(v)==set(data),'keys')
    result={k:c.audit(rec,restore(rec,v[k])) for k,rec in data.items()}
    need(canonical(result)==(here/'carry.json').read_bytes(),'carry result')
    return result
def source_of(body,pos,r):
    # Walk definitions backwards without consulting the forward chain tracker.
    for k in range(pos-1,-1,-1):
        op=body[k]
        if op.startswith('MOV '):
            d,s=map(c.register,op[4:].split(', '))
            if d==r:r=s
        elif op.startswith('OMMA.'):
            d=c.parse(op)[0]
            if d<=r<d+4:return 'matrix',k,r-d
        elif op.startswith('IADD R0,') and r==0:return 'index',k,0
    return 'input',r,0
def negatives(v):
    data=records();bad=0;aliases=0
    for name,x in v.items():
        original=data[name]
        for pos in (0,len(x['sources'])-1):
            damaged=dict(x,sources=x['sources'].copy())
            damaged['sources'][pos]=x['sources'][1]
            try:c.audit(original,restore(original,damaged))
            except (ValueError,IndexError):bad+=1
            else:raise AssertionError('bad store')
        indices=[i for i,s in enumerate(x['body']) if s.startswith('OMMA.')]
        for pos in [indices[0],indices[len(indices)//2],indices[-1]]:
            for piece in (0,1,2,3,4,5):
                changed=dict(x,body=x['body'].copy())
                op,args=changed['body'][pos].split(' ',1)
                parts=args.split(', ')
                r=c.register(parts[piece])
                # Change the actual register while preserving .reuse.
                parts[piece]='R'+str(r^4)+('.reuse' if parts[piece].endswith('.reuse') else '')
                changed['body'][pos]=op+' '+', '.join(parts)
                report=dict(original,body=digest('\n'.join(changed['body']).encode('ascii')))
                try:c.audit(report,restore(report,changed))
                except (ValueError,IndexError):bad+=1
                else:
                    need(piece==5 and source_of(x['body'],pos,r)==source_of(x['body'],pos,r^4) and
                        source_of(x['body'],pos,r)[0]=='input','undetected error')
                    need(report['body']!=original['body'],'alias changed text')
                    try:c.audit(original,restore(original,changed))
                    except ValueError:aliases+=1
                    else:raise AssertionError('input digest accepted a rewrite')
    return bad,aliases
def main():
    dest=here/'trace.json.gz'
    if len(sys.argv)==2:
        out=canonical(collect(Path(sys.argv[1]).resolve(strict=True)))
        if not dest.exists() and here.name=='wide':
            with dest.open('xb') as f:f.write(gzip.compress(out,mtime=0))
        need(out==gzip.decompress(dest.read_bytes()),'transcript')
    raw=dest.read_bytes();need(raw[4:8]==b'\0'*4,'relative only')
    data=json.loads(gzip.decompress(raw))
    result=replay(data)
    bad,aliases=negatives(data)
    need(bad==251 and aliases==9,'error and equivalence counts')
    print(json.dumps(dict(retained=len(data),matrix=sum(x['matrix'] for x in result.values()),
         chains=sum(x['chains'] for x in result.values()),corruptions=bad,equivalent=aliases,device_run=False)))
if __name__=='__main__':main()
