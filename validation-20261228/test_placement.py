"""Synthetic rejection checks. No execution of compiled objects."""
import copy,sys,json,base64,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import placement_tail as tails,placement_image as probes
from stream_protocol import read,need
count=0
def bad(f,*args):
    global count
    try:f(*args)
    except ValueError:count+=1
    else:raise AssertionError('unexpected acceptance')

def main():
    t=read(tails.FILE);p=read(probes.FILE)
    tails.verify(t);probes.verify(p)
    for k in ['pairs','balanced','uneven']:
        u=copy.deepcopy(t);u['bands']['t2'][k]+=1;bad(tails.verify,u)
    for k in ['level_sep','excess_sep','excess_lead']:
        u=copy.deepcopy(t);u['bands']['t4']['bounds'][k][0]=0;bad(tails.verify,u)
    for k in ['normal','event','wall']:
        u=copy.deepcopy(t);u['exceptions'][0][k][0]=0;bad(tails.verify,u)
    for k in ['qualified','new_runs']:
        u=copy.deepcopy(t);u[k]=True;bad(tails.verify,u)
    for k,z in [('stats',[40,0,24,0]),('short',8),('local',[1,0]),('loop','0'*64),
                ('length',314),('markers',[]),('source','1'*64)]:
        v=copy.deepcopy(p);v['images']['both'][k]=z;bad(probes.verify,v)
    need(probes.fixtures()==16,'buffers')
    if len(sys.argv)>1:
        a=read(Path(sys.argv[1]));base=a['original'][0];orig=a['both']
        need(probes.inspect('both',orig,base)[0]==p['images']['both'],'fixture')
        for x,y in [('control&1u','control&2u'),('8160u','8161u'),('slots!=16320u','slots!=16319u')]:
            z=copy.deepcopy(orig);need(x in z[0],'fixture');z[0]=z[0].replace(x,y);bad(probes.inspect,'both',z,base)
        for x,y in [('SR_VIRTUALSMID','SR_FOO'),('SR_GLOBALTIMERLO','SR_ZERO'),('STG.E.128 ','STG.E.64 '),
                    ('OMMA.SF.','MOV.SF.')]:
            z=copy.deepcopy(orig);need(x in z[3],'fixture');z[3]=z[3].replace(x,y,1);bad(probes.inspect,'both',z,base)
        z=copy.deepcopy(orig);z[1]['loop']['count']+=1;bad(probes.inspect,'both',z,base)
        z=copy.deepcopy(orig);b=base64.b64decode(z[2]);z[2]=base64.b64encode(b[:-1]+bytes([b[-1]^1]))
        bad(probes.inspect,'both',z,base)
    print('Rejected',count,'record changes and 16 buffer faults.')
if __name__=='__main__':main()
