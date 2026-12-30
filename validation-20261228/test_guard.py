"""Faults in compiler statistics, operand provenance, annotations and host receipts."""
import sys,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import guard_check as g,guard_host as cpu
from stream_protocol import need,sha,read
CHOSEN='13aa78d6ee49bc117c37e13d586963d11b01a8e3a880ba112487d4c58ef09b35'
def tests(raw=None):
    original=read(g.F);g.verify(original)
    need(sha(cpu.emit())==CHOSEN,'host template')
    hits=[]
    def reject(tag,fun,*args):
        try:fun(*args)
        except ValueError:hits.append(tag)
        else:raise AssertionError('accepted '+tag)
    for name,prop,x in [('both_0','stats',[40,0,0,1]),('or_0','local',[0,0]),('both_1','loop',''),
            ('xor_2','length',263),('both_3','source',''),('original','image',''),('both_2','ptx',''),
            ('xor_3','image',''),('or_1','stats',[40,8,24,24])]:
        altered=copy.deepcopy(original);altered['images'][name][prop]=x
        reject(name+prop,g.verify,altered)
    for tag in ['gpu_runs','qualified']:
        q=dict(original);q[tag]=1
        reject(tag,g.verify,q)
    for kind,index,old,new in [('both_0',7,'R32','R33'),('both_0',7,'R24','R25'),
              ('both_0',3,'R3','R2'),('both_0',0,'R8.','R4.'),('both_0',5,', R36,',', R2,'),
              ('both_3',5,'R20, R36','R24, R36'),('both_3',1,'RZ, R2','R28, R2'),
              ('both_3',1,'R3.reuse','R2.reuse'),('both_3',3,'R16, R8','R12, R8'),
              ('or_0',10,'R32','R34')]:
        q=copy.deepcopy(original['images'][kind]['part'])
        line=q['short'][index];need(old in line,'mutation')
        q['short'][index]=line.replace(old,new)
        reject(kind+str(index),g.flow,q)
    for op in ['MOV R24, R3','IADD.64 R24, R0, R0','STG.E desc[UR6][R10.64], R21','BRA 0x0']:
        q=copy.deepcopy(original['images']['both_3']['part']);q['post'].insert(0,op)
        reject(op,g.flow,q)
    q=copy.deepcopy(original['images']['both_3']['part']);q['post'].pop()
    reject('lost store',g.flow,q)
    q=copy.deepcopy(original);q['images']['both_0']['check']['used'][0]=15
    reject('phantom count',g.verify,q)
    q=copy.deepcopy(original);q['images']['both_3']['part']['bytes']=q['images']['original']['part']['bytes']
    reject('false equality',g.verify,q)
    if raw:
        files=read(Path(raw));ref=files['original'][0]
        for j in range(4):
            v=copy.deepcopy(files['both_3'])
            if j==0:v[0]+=' '
            if j==1:v[1]['loop']['end']-=16
            if j==2:v[2]=('A'if v[2][0]!='A'else'B')+v[2][1:]
            if j==3:v[3]=v[3].replace('OMMA.','OMMX.')
            reject('raw'+str(j),g.extract,'both_3',v,ref)
    need(len(hits)==(32 if raw else 28),'test count')
    return len(hits)
if __name__=='__main__':
    k=tests(sys.argv[1] if len(sys.argv)>1 else None)
    if len(sys.argv)>2:cpu.verify(sys.argv[2])
    print('Rejected',k,'alterations. No live measurements.')
