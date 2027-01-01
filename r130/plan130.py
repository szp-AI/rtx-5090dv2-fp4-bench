"""Proof inputs, original R101 order, and 24 unscored checks of R125."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents130 import need,enc,sha,ROOT,schedule as p,base,packed,runner
def extra(q):
    v=json.loads((packed.HERE/'vectors125.json').read_bytes())
    hashes=[row['hashes'] for row in v['inputs']]
    need([row['k'] for row in v['inputs']]==list(range(4)) and len(hashes)==4,'inputs')
    order=[]
    for i,z in enumerate(hashes):
        for slot,tag in enumerate(p.NEW):
            a=q['arms'][tag]
            order.append(['partial',i,slot,tag,a['grid'],a['nt'],32768,z[3]])
    return dict(anchors=sha(enc(v)),arms=q['arms'],inputs=[s[:2] for s in hashes],order=order,
                words=p.WORDS,speed_credit=0)
def axes():
    q=p.proof()
    v=extra(q)
    s=p.schema()
    m=p.manifest()
    need(sha(enc(q))==s['proof']==m['proof'] and sha(enc(s))==m['schema_sha256'],'plan identity')
    need(q['arms']==v['arms']==s['arms'] and len(v['order'])==24,'program set')
    need(len(q['order'])==717 and m['launches']==2232 and m['held_out']==1728,'row counts')
    return dict(basis=q,partial=v,trial=s)
def special(spec):
    src=[]
    ref=[]
    for i in range(4):
        z=packed.make(i)
        row=packed.verify(i,z)
        (ab,short,long)=z
        need(row['hashes'][:2]==spec['inputs'][i] and row['hashes'][3]==spec['order'][6*i][-1],'packed input')
        src.append((ab,long,32768));ref.append(z)
    return src,ref,{}
def expected(data,row):
    _,ref,labels=data
    _,i,_,_,_,_,n,h=row
    return labels[h] if i==16 else ref[i][1 if n==1 else 2]
def references(plans):
    data=dict(basis=base.inputs_for(plans['basis']),partial=special(plans['partial']))
    for k,d in data.items():
        checked=set()
        for row in plans[k]['order']:
            gold=expected(d,row)
            need(gold.flags.c_contiguous and gold.dtype.name=='float32' and gold.nbytes==p.WORDS*4,'output layout')
            key=id(gold),row[-1]
            if key not in checked:
                need(sha(memoryview(gold))==key[1],'output digest')
                checked.add(key)
        need([[sha(memoryview(x)) for x in a] for a,y,n in d[0]]==plans[k]['inputs'],'wire anchors')
    return data
def preflight(args,stack):
    for k in ('compiler','reference','cupti','range_file'):setattr(args,k,getattr(args,k).resolve(strict=True))
    plan=axes()
    rows=references(plan)
    images,rows['trial'],quiet,eng=runner.prepare(args.compiler,args.reference,plan['trial'])
    need(set(images)==set(p.TAGS) and all(sha(x)==plan['basis']['arms'][k]['image'] for k,x in images.items()),'images')
    need([sha(memoryview(y)) for _,y,n in rows['trial']]==plan['trial']['outputs'],'original data')
    m=runner.helper(args.range_file)
    api=runner.suitectx(stack,m,args.cupti)
    sizes=runner.plans(m,api,None)
    need(set(sizes)==set(p.MODES[1:]) and all(x>0 for x in sizes.values()),'metric sets')
    return dict(plan=plan,rows=rows,images=images,quiet=quiet,eng=eng,profiler=(m,api,sizes))
