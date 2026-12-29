"""Read the hot loop without inferring chain count from destination addresses."""
from pathlib import Path
import sys,re,subprocess,tempfile
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from design67 import need,digest
def disassemble(blob,folder):
    import screen60
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'q.cubin';f.write_bytes(blob)
        dump=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=35).decode('ascii')
    ops={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',dump)}
    loops=screen60.inspect(dump)
    need(loops and loops[0]['mma']==256 and not any('LDL.' in s or 'STL.' in s for s in ops.values()),'loop or spills')
    main=[v for k,v in ops.items() if loops[0]['start']<=k<=loops[0]['end']]
    return dict(loops=loops,text=main,stores=sum('STG.' in r for r in ops.values()))
def project(data,reg):
    records=[];others=[]
    for j,s in enumerate(data['text']):
        if s.startswith('OMMA.'):
            head,tail=s.split(' ',1)
            need(head=='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X','wrong multiply')
            parts=tail.split(', ')
            need(parts[6:]==['URZ','0x0'],'lane')
            fields=[]
            for v in parts[:6]:
                m=re.fullmatch(r'R(\d+)(?:\.reuse)?',v)
                need(m,'register')
                fields.append(int(m[1]))
            records.append([j,*fields])
        elif s.startswith('MOV '):
            m=re.fullmatch(r'MOV R(\d+), R(\d+)(?:\.reuse)?',s)
            need(m,'copy')
            records.append([j,int(m[1]),int(m[2])])
        elif s.startswith('IADD '):
            m=re.fullmatch(r'IADD R(\d+), R(\d+), 0x10',s)
            need(m and m[1]==m[2],'loop count')
            records.append([j,int(m[1])])
        else:others.append([j,s])
    base=data['loops'][0]
    idx=[x[1] for x in records if len(x)==2]
    need(len(idx)==1 and len(others)==4 and len(data['text'])==264 and data['stores']==64,'body shape')
    need([q for _,q in others]==[f'ISETP.NE.U32.AND P0, PT, R{idx[0]}, RZ, PT',
        '@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ','@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ',
        '@P0 BRA '+hex(base['start'])],'predicate')
    return dict(registers=reg,controls=[j for j,_ in others],steps=records,
        body=digest('\n'.join(data['text']).encode('ascii')),branch=base['start'])
def verify(trace):
    # Trace producer links backwards, through copies, for each of four lanes.
    steps=trace['steps'];n=len(steps)
    regs=trace['registers']
    need(0<regs<=170 and sorted(trace['controls']+[x[0] for x in steps])==list(range(264)),'body slots')
    need(steps==sorted(steps) and all(type(v) is int and 0<=v<regs for t in steps for v in t[1:]),'order')
    need(Counter(map(len,steps))=={2:1,3:3,7:256},'instruction mix')
    pairs=Counter((z[2],z[3]) for z in steps if len(z)==7)
    aa={a for a,_ in pairs};bb={b for _,b in pairs}
    need(len(aa)==len(bb)==4 and aa.isdisjoint(bb) and len(pairs)==16 and set(pairs.values())=={16},'4x4')
    read=set();written=set()
    for z in steps:
        if len(z)==7:
            _,out,a,b,acc,m,h=z
            need(all(i%4==0 and i+3<regs for i in [out,a,b,acc]) and m+1<regs,'vector bounds')
            read.update(range(a,a+4));read.update(range(b,b+4))
            written.update(range(out,out+4))
        else:written.add(z[1])
    need(len(read)==32 and not read.intersection(written),'operands')
    def producer(i,r,lane):
        for k in range(i-1,i-n-1,-1):
            curr=steps[k%n]
            if len(curr)==7:
                if lane is not None and curr[2:4]==steps[i][2:4]:
                    need(r==curr[1]+lane,'recurrent input')
                    return k
                need(not (curr[1]<=r<curr[1]+4),'overwritten register')
            elif curr[1]==r:
                need(len(curr)==3,'loop register')
                r=curr[2]
        need(lane is None and r not in written,'control not stationary')
        return r
    meta={};scales=set();lengths=[];renames=0
    for i,z in enumerate(steps):
        if len(z)!=7:continue
        pos,out,a,b,acc,m,h=z
        links={producer(i,acc+lane,lane) for lane in range(4)}
        need(len(links)==1,'source width')
        prev=links.pop()
        lengths.append(pos-steps[prev%n][0]+264*int(prev<0))
        renames+=out!=acc
        first=producer(i,m,None)
        need(meta.setdefault(a,first)==first,'metadata')
        scale=producer(i,m+1,None)
        need(scale==producer(i,h,None),'scale')
        scales.add(scale)
    need(len(set(meta.values()))==4 and len(scales)==1 and sum(lengths)==16*264,'ownership')
    return dict(slots=264,matrix=256,chains=len(pairs),destinations=len({t[1] for t in steps if len(t)==7}),
             updates=16,renames=renames,gap_positions=[min(lengths),max(lengths)])
