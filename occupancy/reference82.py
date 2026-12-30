"""Offline 216-job reference comparisons. Output is a design, never a receipt."""
from pathlib import Path
from fractions import Fraction
from hashlib import sha256
import sys
import json
import subprocess

HERE=Path(__file__).resolve().parent
if sha256((HERE/'split82.py').read_bytes()).hexdigest()!='c8b6390f50da364fce4d2837df2dc134095431a36e97403b21f58b4819249d61':
    raise ValueError('split82.py changed')
sys.path.insert(0,str(HERE))
import split82 as m

TABLES=['012345 354102 120534 435021 201453 543210',
        '210345 035412 421053 354201 142530 503124']


def analyze(table,base):
    p=table.split()
    m.need(all(''.join(sorted(x))=='012345' for x in [*p,*zip(*p)]),'Latin')
    s=''.join(row[int(i)] for row in p for i in base[:36])
    m.need(len(s)==216 and all(s[k]!=s[k-2] for k in range(2,216)),'lag two')
    coverage=len({s[k-2]+s[k] for k in range(216) if k%6>=2})
    proofs=[]
    output=[]
    for g in ((0,1,2),(3,4,5)):
        for d in (0,1):
            for cut in (False,True):
                for inter in (False,True):
                    a,idx=m.design(s,g,d,cut,inter)
                    cert=m.solve(a)
                    proofs.append([idx,cert])
                    avail=m.available(cert)
                    if not inter:
                        m.need(len(avail)==15,'lost contrast')
                    elif table==TABLES[1] and not cut:
                        m.need(avail=={(0,4),(1,5) if g[0]==0 else (2,3)},'interaction')
                    else:
                        m.need(not avail,'unexpected interaction')
                    weights=[]
                    for (l,r),(w,_) in zip(m.PAIRS,cert,strict=True):
                        if w is None:
                            continue
                        den,num=w
                        v=[Fraction(int(x),int(den)) for x in num]
                        # Synthetic times in ns. Position, input and ordered history
                        # are arbitrary shared terms. Optionally vary history by input.
                        pred=0
                        for k,z in zip(idx,v,strict=True):
                            h=int(s[k-2:k])
                            nuisance=30000000+12345*(k//36)+7103*((k%18)**2)+h*(2345+inter*561*(k//36))
                            pred+=z*(nuisance+300000*(int(s[k])==l))
                        m.need(pred==300000,'synthetic signal')
                        weights.append(dict(pair=[m.NEW[l],m.NEW[r]],num=list(map(int,num)),den=int(den),
                                            norm2_squared=str(sum(x*x for x in v)),norm1=str(sum(map(abs,v)))))
                    output.append(dict(group=g,direction=d,within_row=cut,input_history=inter,
                                       indices=idx,weights=weights))
    buf=json.dumps([p,s,proofs],separators=(',',':')).encode()
    reply=subprocess.check_output(['node',HERE/'reference82.cjs'],input=buf,timeout=60)
    m.need(json.loads(reply)==[coverage,240],'cross-check')
    return dict(table=p,order=[m.NEW[int(x)] for x in s],coverage=coverage,models=output)


if __name__=='__main__':
    base=m.freeze(Path(sys.argv[1]).resolve())
    plans=[analyze(t,base) for t in TABLES]
    m.need([v['coverage'] for v in plans]==[18,24],'lag coverage')
    print(json.dumps(dict(device_run=False,plans=plans),separators=(',',':')))
