"""Freeze a four-level study and a same-size change to the operand order."""
from pathlib import Path
import sys,json
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import split99 as g,paths99 as trace
from split99 import HERE,need,sha,enc,MMA,OPS,WORDS
from labels99 import markers
PICKS={'s04':3,'s08':9,'s16':15,'s32':21,'alt8':51,'grp8':57}
def mapping(r,c):
    need([r,c] in g.SHAPES,'block')
    p=64//(r*c)
    owners=[None]*8192
    for w,l,j,h in g.product(range(p),range(32),range(r*c),range(4)):
        row=w//(8//c)*r+j//c
        col=w%(8//c)*c+j%c
        address=(16*row+l//4+8*(h//2))*64+8*col+(l%4)*2+h%2
        need(0<=address<8192 and owners[address] is None,'bijection')
        owners[address]=bytes([w,l,j,h])
    need(None not in owners,'coverage')
    return sha(b''.join(owners))

def family(name):
    records,traces=trace.readset(name)
    keys=[]
    for row,t in zip(records,traces):
        x=row['case']
        need(row['unit_sha256']==sha(g.source(x,name=='tagged').encode('ascii')),'program')
        keys.append(trace.check(row,t))
    regs=[x['registers'] for x in records]
    stats=dict(count=len(records),images=len({x['cubin_sha256'] for x in records}),
        programs=len({x['unit_sha256'] for x in records}),register_range=[min(regs),max(regs)],
        loop_rows=sum(len(w[0]) for w in traces),exit_rows=sum(len(w[1]) for w in traces),
        short_one=sum(a['short']==a['fragments'] for a in keys),
        short_two=sum(a['short']==2*a['fragments'] for a in keys),
        split=sum(a['parts']>1 for a in keys),
        totals={k:sum(a[k] for a in keys) for k in ['chains','merged','loop_mma','loop_other','moves','renamed']},
        spill_bytes=sum(x['loads']+x['stores'] for x in records),all_features=sha(enc(keys)))
    need(stats['short_one']+stats['short_two']==324,'short branches')
    return records,traces,keys,stats
def study():
    old,pri,_,b=family('base')
    new,now,flow,t=family('tagged')
    need(b['short_one']==282 and t['short_two']==324,'branches')
    same_body=sum(x[0]==y[0] for x,y in zip(pri,now))
    same_post=sum(x[1]==y[1] for x,y in zip(pri,now))
    rg=Counter(y['registers']-x['registers'] for x,y in zip(old,new))
    selected={}
    for name,i in PICKS.items():
        x=new[i];v=flow[i];r,c,s,tour,un,opt=x['case'];f=r*c
        need([r,c,s,tour,un,opt]==[1,1 if name.startswith('s') else 2,
             int(name[1:]) if name.startswith('s') else 8,'group' if name=='grp8' else 'linear',128,'-O3'],'fixed study')
        need(v['shortest']==v['longest']==f*s and v['loop_other']==5 and v['renamed']==0,'dependences')
        threads=256;grid=32640//(8*f)
        need(grid*8*f*128==WORDS and grid%170==0 and threads*x['registers']<=65536,'grid')
        selected[name]=dict(index=i,case=x['case'],digest=x['cubin_sha256'],registers=x['registers'],
             flow=v,grid=grid,threads=threads,checks=markers(s),per_job_adds=WORDS*(s-1),
             operand_groups=grid*8*(r+c),independent_outputs=WORDS)
    u,v=selected['alt8'],selected['grp8']
    need(u['flow']['both']==0 and v['flow']['both']==112 and u['registers']==v['registers']==82,'ordering pair')
    return dict(device=False,measured_TOPS=None,credit_per_job=OPS,words=WORDS,mma=MMA,
       mapping=[dict(shape=[r,c],digest=mapping(r,c)) for r,c in g.SHAPES],
       base=b,tagged=t,same_body=same_body,same_exit=same_post,
       register_delta=sorted(map(list,rg.items())),chosen=selected)

def frozen():
    d=study()
    need(enc(d)+b'\n'==(HERE/'selection99.json').read_bytes(),'selection')
    return d
def compile_picks(folder):
    q=frozen()['chosen']
    rows,flows=trace.readset('tagged')
    status,images,code=g.build(folder,[q[k]['case'] for k in PICKS],True)
    import pack99
    for name,test,image,asm in zip(PICKS,status,images,code):
        i=PICKS[name]
        need(test==rows[i] and sha(image)==q[name]['digest'] and pack99.convert(test,asm)==flows[i],'candidate')
    return dict(zip(PICKS,images))
if __name__=='__main__':
    if sys.argv[1:]==['--create']:
        with (HERE/'selection99.json').open('xb') as dest:dest.write(enc(study())+b'\n')
    elif len(sys.argv)==3 and sys.argv[1]=='--compiler':
        print('Rebuilt',len(compile_picks(Path(sys.argv[2]))))
    else:need(len(sys.argv)==1,'arguments')
    d=frozen()
    print(d['base']['short_one'],d['tagged']['short_one'],d['tagged']['totals'],list(d['chosen']))
