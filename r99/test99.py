"""Adversarial tests of dataflow, including changed but digest-matched loops."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths99 import readset,check,need,enc,sha,decode
def mutations(row,t):
    core,tail=t
    order=[i for i,x in enumerate(core) if len(x)==7]
    old=core[order[-1]]
    other=next(core[j] for j in order if core[j][3]!=old[3])
    # Keep the original register widths, affecting the final input dependency.
    yield [0,order[-1],3,other[3]]
    yield [0,order[0],2,core[order[0]][1]]
    stores=[i for i,v in enumerate(tail) if v and v[0]==3]
    yield [1,stores[-1],1,row['registers']]
    yield [1,stores[0],-1,[]]
    dest=next((i for i,v in enumerate(tail) if v and v[0]==2),None)
    if dest is not None:yield [1,dest,3,tail[dest][2]]
def run():
    total=[]
    for label in ['base','tagged']:
        records,traces=readset(label)
        for i,(q,t) in enumerate(zip(records,traces)):
            original=q['body']
            for m in mutations(q,t):
                group,index,key,fake=m
                row=t[group][index]
                old=row[key] if key>=0 else row
                need(old!=fake,'edit')
                if key>=0:row[key]=fake
                else:t[group][index]=fake
                if not group:q['body']=sha(enc([decode(q,v) for v in t[0]]))
                try:check(q,t)
                except ValueError:pass
                else:raise AssertionError((label,i,m))
                finally:
                    if key>=0:row[key]=old
                    else:t[group][index]=old
                    q['body']=original
                total.append([label,i,*m,q['body']])
    need(len(total)==3168,'tests')
    if sys.argv[1:]==['--pipe']:print(enc([r[:-1] for r in total]).decode())
    else:
        need(len(sys.argv)==1,'usage')
        print('R99 intentionally altered dependencies, operand aliases, stores and merges rejected',len(total))
if __name__=='__main__':run()
