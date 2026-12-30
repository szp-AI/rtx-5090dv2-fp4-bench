"""Adversarial checks for the copy outside the six-fragment loop."""
import sys,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import six_scale as s
from stream_protocol import read,need
old=read(s.st.FROZEN)['details'];rows=read(s.FROZEN)['details']
s.proof(rows,old)
def reject(f,*args):
    global count
    try:f(*args)
    except ValueError:count+=1
    else:raise AssertionError('accepted changed data')
count=0
def same(src,k):
    need(s.source_check(src,k)==old[k[5:]][0],'not the old map')
for m in 'hv':
    k=f'prmt_{m}_012345_64'
    src=(s.ROOT/f'six_scale_{m}.cu').read_text('ascii')
    same(src,k)
    for a,b in [('0x7654','0xf654'),('dup0,s0);','s0,dup0);'),('dup0,s0);','dup0,s1);'),
                ('"r"(s0)','"r"(s1)'),('k<65536','k<65535'),('d[4][k]','d[2][k]')]:
        need(a in src,'source fixture');reject(same,src.replace(a,b,1),k)
    for j,change in [(4,65),(5,4),(6,1),(9,383),(10,1),(11,4),(12,5),(14,1),(15,[[4,1],[6,382],[8,1]]),(18,11),(19,[])]:
        v=copy.deepcopy(rows);v[k][j]=change;reject(s.proof,v,old)
    v=dict(rows);del v[k];reject(s.proof,v,old)
    if len(sys.argv)>1:
        root=Path(sys.argv[1]);cat=s.build.plans();q=s.sb.bind(Path(sys.argv[2]))[1]
        d=read(root/('batch-%03d.json.gz'%(list(cat).index(k)//12*12)))[k]
        need(s.inspect(d,k,cat,q,old)==rows[k],'good listing')
        for a,b in [('0x7654','0x7655'),('LDG.E.128.','LDG.E.064.'),('PRMT ','MOV '),('0x10000, UPT','0x10001, UPT')]:
            bad=copy.deepcopy(d);need(a in bad[2],'fixture')
            bad[2]=bad[2].replace(a,b,1)
            reject(s.inspect,bad,k,cat,q,old)
print('Rejected',count,'source, summary and listing changes.')
