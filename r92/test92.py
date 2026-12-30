"""Boundary and association checks for the numerical screen."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import probe92 as p
from stress92 import fixture
def check_mutations():
    a,y=fixture('m2e',64,'constant_gap')
    def score():return p.evaluate('m2e',64,a,y)
    def fail():
        try:score()
        except ValueError:return
        raise AssertionError('invalid sequence passed')
    p.need(score()['passes'],'control')
    n=0
    for j in [0,1,47,48,143,144,239,240,286,287]:
        old=y[j]
        for z in [True,1-old,2,0.0]:
            y[j]=z;fail();n+=1
        y[j]=old
        for k in ['tag','slot','width','index',*p.TIMES]:
            v=a[j*9+8]
            x=v[k]
            v[k]=False;fail();n+=1
            v[k]=x
        ref=a[j*9];tag=ref['tag']
        ref['tag']='q0' if tag!='q0' else 'c8x64'
        fail();n+=1;ref['tag']=tag
    a.pop();fail();n+=1
    return n
def enumerations():
    # Evaluate both possible last outcomes for an adaptive common law.
    # The sign score cannot award more than one of the two choices.
    total=0
    for ref in range(127):
        for value in range(127):
            wins=int(8*value>ref)+int(8*value<ref)
            p.need(wins==1-int(8*value==ref),'sign or tie')
            total+=1
    return total
def arbitrary():
    # Predetermining the last tag after looking at all past outcomes can
    # still be uninformative about the next label. A known future assignment
    # can, however, generate a perfect score even with no intended speedup.
    passed=0
    for arm in p.TAGS[2:]:
        for width in p.WIDTHS:
            for kind in ('edge','under','last_clock','second_control','constant_gap','equal'):
                s=p.evaluate(arm,width,*fixture(arm,width,kind))
                p.need(s['passes']==(kind in ('edge','constant_gap')),'clock')
                for b,z in s['comparison'].items():
                    for t,c in z['times'].items():
                        if kind=='edge':p.need(c['total']==95,'edge')
                        if kind=='under':p.need(c['total']==94,'near')
                        if kind=='equal':p.need(c['total']==0 and c['ties']==144,'strict')
                passed+=1
    return passed
if __name__=='__main__':
    p.need(len(sys.argv)==1,'mode')
    print('Mutations rejected',check_mutations(),'paired actions',enumerations(),'clock and assignment cases',arbitrary())
