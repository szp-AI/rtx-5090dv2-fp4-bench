"""Verify cyclic accumulator flow using the previous writer of each input pair."""
from pathlib import Path
import sys,re,struct,json
from collections import defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import warp12_emit as gen,warp12_host as host,warp12_compile as compiler
from warp12_emit import need,digest,enc
from stream_protocol import WORDS,OPS
OM='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '
PAD='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ'
TARGET=HERE/'warp12_code.json'
def lines(meta,asm):
    ops=re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',asm)
    words=[int(k,16)for k in re.findall(r'/\* 0x([0-9a-f]{16}) \*/',asm)]
    need([int(x,16)for x,_ in ops]==list(range(0,16*len(ops),16)) and
        len(words)==2*len(ops) and digest(struct.pack('<%dQ'%len(words),*words))==meta['text'],'code bytes')
    need('code for sm_120a' in asm and asm.count('Function : orbit')==1,'target')
    return [x.strip()for _,x in ops]
def ext(r):
    need(re.fullmatch(r'R[0-9]+',r),'register')
    return int(r[1:])
def ring(index,n):
    return zip(index,index[1:]+[index[0]+n])
def trace(mm,uf,boxes,moves,reg):
    need(len(mm)==12*uf,'instruction count')
    chain=defaultdict(list);physical=defaultdict(list)
    vectors=set();dest=set();scalar=set();a={};b={}
    for i,r in enumerate(mm):
        need(len(r)==8 and r[6:]==['URZ','0x0'],'MMA fields')
        d,x,y,c,h,z=map(ext,r[:6])
        need(not (d|x|y|c)%4 and h%2==0,'register tuple alignment')
        dest.update(range(d,d+4));dest.update(range(c,c+4))
        vectors.update(range(x,x+4));vectors.update(range(y,y+4))
        scalar.update([h,h+1,z])
        need(a.setdefault(x,h)==h and b.setdefault(y,z)==z,'stable descriptors')
        chain[x,y].append(i)
        physical[d].append(i)
    need(max(dest|vectors|scalar)<reg and dest.isdisjoint(scalar|vectors|set(moves)) and
        not set(a)&set(b) and vectors.isdisjoint(set(moves)),'no vector clobber')
    need(len(chain)==12 and len(a)==len(set(a.values()))==sum(h for *_,h,w in boxes) and
         len(b)==sum(w for *_,w in boxes) and len(set(b.values()))==len(boxes),'shape')
    # Compare bipartite components, independent of the register allocation.
    incidence=defaultdict(list)
    for x in a:
        keys=tuple(sorted(t for u,t in chain if u==x))
        incidence[keys].append(x)
    need(sum(map(len,incidence))==len(b) and sorted((len(v),len(k))for k,v in incidence.items())==
         sorted((h,w)for *_,h,w in boxes),'matrix incidence')
    intervals=[]
    for indices in chain.values():
        need(len(indices)==uf,'updates')
        for i,j in ring(indices,len(mm)):
            # C of the next logical update must read exactly the last D,
            # with no clobber even across the branch back to the loop.
            d=mm[i][0]
            need(mm[j%len(mm)][3]==d,'accumulator source')
            need(all(mm[t%len(mm)][0]!=d for t in range(i+1,j)),'overwritten')
            intervals.append(j-i)
    pg=[j-i for ix in physical.values()for i,j in ring(ix,len(mm))]
    return dict(distinct_destinations=len(physical),renamed=sum(r[0]!=r[3]for r in mm),
        logical_range=[min(intervals),max(intervals)],physical_range=[min(pg),max(pg)])
def parse(mm):
    need(all(x.startswith(OM)for x in mm),'E2M1 sparse K128 path')
    parts=[x[len(OM):].split(', ')for x in mm]
    return [[s.replace('.reuse','')for s in v]for v in parts],[sum('.reuse'in s for s in v)for v in zip(*parts)]
def kernel(meta,asm,plan):
    kind,order,dup,uf=plan
    form=list(gen.bands(kind))
    ops=lines(meta,asm)
    need(not any(meta[k]for k in ('stack','spillin','spillout'))and
         len(form)==len(meta['loops'])and not any('WARPSYNC' in s or 'BAR.SYNC' in s for s in ops),'resources')
    need(asm.count('STG.')==48*len(form) and asm.count('OMMA.')==(12*uf+24)*len(form),'static counts')
    paths=[];previous=0
    for record,(_,count,boxes)in zip(meta['loops'],form,strict=True):
        lo=record['start']//16
        hi=record['end']//16
        head=ops[previous:lo];seq=ops[lo:hi+1];previous=hi+1
        need(0<=lo<hi<len(ops) and head.count('UMOV UR4, URZ')==1 and
             record['count']==len(seq)and record['mma']==12*uf,'loop span')
        need(seq[-1]==f'BRA.U UP0, {lo*16:#x}'and seq.count(f'UIADD3 UR4, UPT, UPT, UR4, {uf:#x}, URZ')==1 and
             seq.count('UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT')==1,'loop control')
        moves=[ext(s.split(' ')[1][:-1])for s in seq if s.startswith('MOV ')]
        pads=seq.count(PAD)
        need(len(seq)==uf*12+3+pads+len(moves)and pads==record['pads'],'other loop instructions')
        need(not any(v in ' '.join(seq)for v in ('LDG.','STG.','LDL.','STL.','LDS.','STS.')),'memory')
        reads=[s for s in head if 'LDG.'in s]
        r=sum(h for *_,h,w in boxes);c=sum(w for *_,h,w in boxes)
        need(len(reads)==2*r+c+len(boxes) and sum(s.startswith('LDG.E.128.CONSTANT ')for s in reads)==r+c and
             sum(s.startswith('LDG.E.CONSTANT ')for s in reads)==r+len(boxes),'global loads')
        copies=[s.replace('.reuse','').split(', ')for s in head if s.startswith('PRMT ')]
        need(all(x[1]==x[3]and int(x[2],16)&0xbbbb==0x3210 for x in copies),'identity')
        need(len(copies)==(r-len(boxes))*dup and len(moves)==(r-len(boxes))*(not dup),'scale handling')
        pre,_=parse([s for s in head if s.startswith('OMMA.')])
        need(len(pre)==24 and sum(x[3]=='RZ'for x in pre)==12,'two-step layout path')
        current,reuse=parse([s for s in seq if s.startswith('OMMA.')])
        need(len(current)==12*uf and set(map(lambda x:ext(x[0]),current))==set(record['destinations']),'destinations')
        flow=trace(current,uf,boxes,moves,meta['reg'])
        if dup:need(flow['renamed']==0 and flow['logical_range']==[12,12],'expected layout')
        paths.append(dict(**flow,warps=count,loads=[r+c,r+len(boxes)],moves=len(moves),copies=len(copies),
               instructions=len(seq),pads=pads,reuse=reuse,body=digest(enc(seq))))
    return dict(**{k:meta[k]for k in ['source','image','text','ptx','reg']},length=len(ops),paths=paths)
def report(asm,folder,route,log):
    rows,stamp=compiler.records(asm)
    data={k:kernel(*rows[k],plan)for k,plan in gen.variants().items()}
    return dict(schema='warp12-code-1',gpu=None,images=data,cache=stamp,
       geometry=digest((HERE/'warp12_geometry.json').read_bytes()),words=WORDS,ops=OPS,host=host.audit(folder,route,log))
def summary(doc):
    allpaths=[];stats={}
    for key,plan in gen.variants().items():
        kind,order,dup,uf=plan
        spec=doc['images'][key]
        paths=spec['paths']
        need(spec['source']==digest(gen.source(*plan).encode('ascii')),'rebuild sources')
        need(spec['reg']==116-2*(kind=='peak')-2*(order=='col'),'measured registers')
        need(sum(t['warps']for t in paths)==2720 and
             sum(t['warps']*12*uf*(65536//uf)*32768 for t in paths)==OPS,'total work')
        totals=[sum(t['warps']*t['loads'][j]for t in paths)//170 for j in (0,1)]
        need(totals==([120,66]if kind=='sum'else [126,68]),'observed loads')
        for t in paths:
            need(t['instructions']==uf*12+3+t['pads']+t['moves'] and 12<=t['distinct_destinations']<=24 and
                (t['logical_range']==[12,12])==dup,'shape')
            if dup:need(not t['moves']and not t['renamed'],'copy paths')
        allpaths.extend(paths)
        if uf==64 and dup:
            stats[key]=dict(reg=spec['reg'],length=spec['length'],reuseB=[v['reuse'][2]for v in paths],
                  inner=[v['instructions']for v in paths])
    need(len({x['text'] for x in doc['images'].values()})==32 and set(doc['images'])==set(gen.variants()),'distinct images')
    need(doc['host']['host']==digest(host.emit()) and doc['host']['route']==digest(host.cube())
         and doc['host']['log']==digest(enc(list(host.expected()))),'host source and expected checks')
    return dict(selected=stats,loops=len(allpaths),renaming_paths=sum(x['renamed']>0 for x in allpaths),
      moved=sum(x['renamed']for x in allpaths),wide=sum(x['distinct_destinations']>12 for x in allpaths),
      static_mma=sum(x['instructions']-3-x['pads']-x['moves']for x in allpaths),
      min_gap=min(x['logical_range'][0]for x in allpaths),max_gap=max(x['logical_range'][1]for x in allpaths),
      destinations=max(x['distinct_destinations'] for x in allpaths),reference_words=doc['host']['reference_words'])
def listed():
    q=json.loads(TARGET.read_bytes())
    need(enc(q)==TARGET.read_bytes()and q['schema']=='warp12-code-1'and q['gpu']is None and
         q['words']==WORDS and q['ops']==OPS and q['geometry']==digest((HERE/'warp12_geometry.json').read_bytes()),'report')
    return q
if __name__=='__main__':
    if sys.argv[1:]!=['--verify']:
        need(len(sys.argv)==6 and sys.argv[1]in ('--audit','--freeze'),'option and four paths')
        full=report(*map(Path,sys.argv[2:]))
        summary(full)
        if sys.argv[1]=='--freeze':
            with TARGET.open('xb')as f:f.write(enc(full))
        need(listed()==full,'replay')
    print('Static code only',summary(listed()))
