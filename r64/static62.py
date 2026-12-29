"""Host-only inspection of the pinned candidate images, with no device context."""
from pathlib import Path
import json,sys,subprocess,tempfile,re,os
from collections import Counter
home=Path(__file__).resolve().parent
release=home.parent if (home.parent/'r61').is_dir() else home.parent/'release'
sys.path.insert(0,str(release/'r61'))
import review,preflight
from protocol import need,sha
def records(root):
    plan=review.frozen();arms=plan['arms']
    bins=preflight.compile_set(root,arms)
    import screen60
    with tempfile.TemporaryDirectory(dir=home) as t:
        f=Path(t)/'probe.cubin'
        for name in sorted(arms):
            f.write_bytes(bins[name])
            s=subprocess.check_output([str(root/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=30,env={
                **os.environ,'PATH':str(root)+os.pathsep+os.environ['PATH']}).decode('ascii')
            rows={int(k,16):r.strip() for k,r in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',s)}
            blocks=screen60.inspect(s)
            yield name,arms[name],rows,blocks
def proof(name,g,ops,loops):
    need(len(loops)==(2 if name=='q0' else 1) and (name!='q0' or loops[1]['mma']==16),'loop count')
    # q0 has a separate remainder path. The formal length is divisible by 16.
    a,b=loops[0]['start'],loops[0]['end']
    tail=[s for i,s in ops.items() if i>b and 'STG.' in s]
    ins=[s for i,s in ops.items() if a<=i<=b]
    layout=4 if name=='q0' else 2
    un=16 if name=='q0' else g['case'][1]
    n=layout**2
    rows=[];moves=[]
    for i,s in enumerate(ins):
        if s.startswith('MOV '):moves.append(s);continue
        if not s.startswith('OMMA'):continue
        need(s.startswith('OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '),'OMMA')
        d,A,B,c,M,H,cu,offset=s.split(' ',1)[1].split(', ')
        need(cu=='URZ' and offset=='0x0','metadata')
        v=[int(w.split('.')[0][1:]) for w in (d,A,B,c,M,H)]
        rows.append((*v,i,tuple(k.endswith('.reuse') for k in [A,B,c,M,H])))
    pairs=Counter((A,B) for d,A,B,c,M,H,i,r in rows)
    need(len(pairs)==n and set(pairs.values())=={un},'balanced')
    need(len({A for A,B in pairs})==len({B for A,B in pairs})==layout,'Cartesian')
    ma={};sc=set();times={k:[] for k in pairs};ruse=Counter()
    live={};first={};bad=[]
    for idx,(d,A,B,c,M,H,i,r) in enumerate(rows):
        k=A,B
        times[k].append(i)
        if A in ma:need(ma[A]==M,'metadata')
        ma[A]=M;sc.add(H)
        for j,v in enumerate(r):ruse[j]+=int(v)
        if c not in live:
            first[c]=k
            live[c]=k
        if live[c]!=k:bad.append([idx,c,live[c],k])
        live[d]=k
    need(not bad,'def-use '+str(bad[:3]))
    need(len(first)==n and all(live[t]==v for t,v in first.items()),'loop carry')
    need(len(set(ma.values()))==layout and len(sc)==1,'metadata registers')
    slots=[j-i for t in times.values() for i,j in zip(t,t[1:]+[t[0]+len(ins)])]
    nominal_chains=g['nt']//32*g['grid']*len(first)
    need(nominal_chains==32640,'grid volume')
    changed=sum(c!=d for d,A,B,c,M,H,i,r in rows)
    stores=Counter(int(s.rsplit(', R',1)[1]) for s in tail if ', R' in s)
    expected=Counter(i+j for i in first for j in range(4))
    need(len(expected)==4*n,'accumulator alias')
    need(stores==expected,'stores')
    counts=Counter(slots)
    need(sum(k*v for k,v in counts.items())==n*len(ins),'repetition')
    return dict(grid_chains=nominal_chains,matrix=len(rows),pairs=n,repeats=un,carry=len(first),changed=changed,
        output_scalars=len(stores),stores_exact=stores==expected,
        missing=len(expected-stores),extra=len(stores-expected),
        instruction_distance={str(k):v for k,v in sorted(counts.items())},reuse=[ruse[i] for i in range(5)])

def collect(folder):
    z={}
    for name,g,ops,loops in records(folder):
        z[name]=proof(name,g,ops,loops)
    need(len(z)==10,'count')
    for u in (32,64,128):
        vals=[z[f'c{w}x{u}'] for w in [4,8,16]]
        need(vals[0]==vals[1]==vals[2],'group equality')
    return z
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2,'offline compiler directory')
    results=collect(Path(sys.argv[1]).resolve(strict=True))
    dest=home/'chains.json'
    if dest.exists():need(results==json.loads(dest.read_bytes()),'transcript')
    else:
        with dest.open('xb') as f:f.write((json.dumps(results,indent=2,sort_keys=True)+'\n').encode())
    print('Matched 10 offline images and accumulator chains. No device runs.')
