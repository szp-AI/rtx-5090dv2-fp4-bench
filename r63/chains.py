"""Verify independent chains, rectangular operand coverage and register copies.
Static checks do not replace output verification on a device.
"""
from pathlib import Path
from collections import Counter
import sys,re,json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import wide as w
from wide import need,canonical,digest
def chosen():
    return [[8,k,'cols',u]+([opt] if opt=='-O1' or u==32 else []) for k in 'hv' for u in (8,16,32) for opt in ('-O1','-O3')]
def name(case):
    return 'x'+case[1]+str(case[3])+'O'+(case[4][-1] if len(case)==5 else '3')
def register(arg):
    need(re.fullmatch(r'R[0-9]+(?:\.reuse)?',arg),'operand')
    return int(arg.partition('.')[0][1:])
def parse(line):
    need(line.startswith('OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '),'matrix kind')
    parts=line.split(' ',1)[1].split(', ')
    need(parts[6:]==['URZ','0x0'],'lane selection')
    return list(map(register,parts[:6]))
def audit(item,ops):
    case=item['case'];baseline=case==['q0']
    n=16 if baseline else 24
    un=16 if baseline else case[3]
    loop=item['loops'][0]
    b,e=loop['start'],loop['end']
    main=[ops[k] for k in range(b,e+16,16)]
    need(len(main)==loop['count'] and digest('\n'.join(main).encode('ascii'))==item['body'],'assembly')
    need(item['loads']==item['stores']==item['stack']==item['local']==item['loads_main']==0,'memory')
    seq=[];positions=[];writes=set();vec=set()
    for i,line in enumerate(main):
        if line.startswith('MOV '):
            dst,src=map(register,line[4:].split(', '))
            seq.append(('move',dst,src))
            writes.add(dst)
        elif line.startswith('OMMA.'):
            d,a,bt,c,m,h=parse(line)
            need(all(x%4==0 for x in [d,a,bt,c]),'vector registers')
            seq.append(('op',d,a,bt,c,m,h));positions.append(i)
            writes.update(range(d,d+4))
            vec.update(range(a,a+4));vec.update(range(bt,bt+4))
        elif baseline and line in ('IADD R0, R0, 0x10','ISETP.NE.U32.AND P0, PT, R0, RZ, PT','@P0 BRA 0x5e0'):
            if line.startswith('IADD '):writes.add(0)
        else:
            need(line.startswith(('UIADD3 ','UISETP.','@!UPT UIADD3 ','BRA.U ')),'other op '+line.split()[0])
    need([sum(op.split(', ')[k].endswith('.reuse') for op in main if op.startswith('OMMA.')) for k in range(1,6)]==item['reuse'],'reuse annotation')
    need(writes.isdisjoint(vec) and max(writes|vec)<item['registers'],'source registers')
    need(len(positions)==n*un==loop['mma'],'iterations')
    # Model two trips. At every consume point the operand group must be the
    # newest definition of this exact (A, B) pair, including across the branch.
    regs=list(range(item['registers']))
    counts=Counter();first={};meta={};lines={};scales={};stats=Counter()
    for trip in range(2):
        cur=0
        for step in seq:
            if step[0]=='move':
                _,d,s=step;regs[d]=regs[s]
                continue
            _,d,a,bt,c,m,h=step
            key=a,bt
            if key not in first:
                need(regs[c:c+4]==list(range(c,c+4)),'initial vector')
                first[key]=c
                lines[key]=[]
            else:need(regs[c:c+4]==[(key,counts[key],k) for k in range(4)],'accumulator path')
            need(type(regs[m]) is type(regs[h]) is int and regs[m+1]==regs[h],'metadata or scale collision')
            if not trip:
                stats['moves']+=d!=c
                lines[key].append(positions[cur])
                if a in meta:need(meta[a]==regs[m],'row metadata')
                meta[a]=regs[m]
                if key in scales:need(scales[key]==regs[h],'scale field')
                scales[key]=regs[h]
            else:need(meta[a]==regs[m] and scales[key]==regs[h],'operand stability')
            cur+=1
            counts[key]+=1
            regs[d:d+4]=[(key,counts[key],k) for k in range(4)]
        need(len(counts)==n and set(counts.values())=={un*(trip+1)},'all chains')
        for key,c in first.items():
            need(regs[c:c+4]==[(key,counts[key],k) for k in range(4)],'closing branch')
    # Component sizes come from connected operand sets, independent of the
    # source grid. Distinct scale source registers separate the two panels.
    sizes=[]
    for scale in set(scales.values()):
        edges={key for key in scales if scales[key]==scale}
        aa={a for a,bt in edges};bb={bt for a,bt in edges}
        need(edges=={(a,bt) for a in aa for bt in bb},'rectangle')
        sizes.append((len(aa),len(bb)))
    dims=[(4,4)]+([] if baseline else [w.shape(case[1])])
    need(sorted(dims)==sorted(sizes) and len(vec)==sum(x+y for x,y in dims)*4,'shape')
    need(len(set(meta.values()))==len(meta)==sum(x for x,y in dims),'metadata count')
    slot=[b-a for q in lines.values() for a,b in zip(q,q[1:]+[q[0]+len(main)])]
    need(len(slot)==n*un and sum(slot)==n*len(main) and min(slot)>0,'positions')
    stores=[line for k,line in ops.items() if k>e and line.startswith('STG.')]
    expected=Counter(reg+j for reg in first.values() for j in range(4))
    actual=Counter(register(row.rsplit(', ',1)[1]) for row in stores)
    need(len(expected)==4*n and expected==actual,'output registers')
    return dict(parts=sorted([list(q) for q in sizes]),chains=n,rename=stats['moves'],
        locations=n*4,min_slots=min(slot),max_slots=max(slot),matrix=n*un,loop_slots=len(main),
        pairs_per_sm=n*(12 if baseline else 8),reuse=list(item['reuse']),
        slots={str(k):v for k,v in sorted(Counter(slot).items())})
def inventory():
    data=[]
    for p,cases in [('binaries.json',[['q0']]+w.cases()),('extended.json',w.extra())]:
        doc=json.loads((here/p).read_bytes())
        need([v['case'] for v in doc]==cases,'configuration order')
        for q in doc:
            text=w.Q if q['case']==['q0'] else w.code(q['case'])
            need(digest(text.encode('ascii'))==q['unit_sha256'],'translation unit')
            need(q['loads']==q['stores']==q['local']==q['stack']==q['loads_main']==0,'no spill')
            if q['case']!=['q0']:
                l,=q['loops']
                need(l['mma']==24*q['case'][3] and l['count']==l['mma']+l['other']+l['pads'],'loop')
        data+=doc
    need(len(data)==len({p['cubin_sha256'] for p in data})==129 and
        len({p['body'] for p in data[1:]})==56,'count')
    return data
def main():
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2,'python -I -B chains.py NVRTC_DIR')
    items=inventory()
    rec,_,ops=w.compile_set(Path(sys.argv[1]).resolve(strict=True),[['q0']]+chosen())
    report={}
    for item,code in zip(rec,ops,strict=True):
        need(item in items,'stable image')
        k='q0' if item['case']==['q0'] else name(item['case'])
        report[k]=audit(item,code)
        print(k,report[k]['rename'],report[k]['min_slots'],report[k]['max_slots'])
    need(len(report)==13,'arm count')
    dest=here/'carry.json'
    if not dest.exists() and here.name=='wide':
        with dest.open('xb') as f:f.write(canonical(report))
    need(dest.read_bytes()==canonical(report),'changed assembly')
if __name__=='__main__':main()
