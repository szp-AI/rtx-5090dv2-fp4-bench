"""CPU-only regression suite. No live instrumentation."""
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit as a
def run():
    p,data=a.load()
    summary=a.summarize(p,data)
    a.need((summary['planned'],summary['measured'],summary['passed'],summary['error'])==(78,1,0,-564),'gate')
    a.need(summary['l1']==8132 and summary['cumulative_range']==[-564,419],'differences')
    a.need(not summary['bound']['survivors'] and summary['bound']['pairs']==509,'bounds')
    a.need(all(x['late']['T_A'][i]<x['early']['T_A'][i]*.63 for x in summary['sensitivity'] for i in [0,1]),'rates')
    def edit(q,path,value):
        *keys,last=path
        for key in keys:q=q[key]
        q[last]=value
    cases=[
        (['complete'],True),(['first_inverted'],False),(['sequence'],'ETAHJQGhj'),(['extra'],0),
        (['shared'],0),(['stopped'],'pass'),(['program'],'x'),(['configs','T'],2472),
        (['overflow'],1),(['reason'],0),(['ms'],0),(['completed'],317),(['capacity'],318),
        (['first',2],1),(['first',8],1),(['warm',7,3],1),(['warm',0,4],float('nan')),
        (['pre',0],401),(['post',1],63),(['checks',1,1,5],8),(['checks',2,3],1),
        (['checks',3,0],1),(['checks',1,2],35),(['bins',0,0],16129),(['bins',0,3],564),
        (['bins',0,4],1),(['bins',0,5],1),(['bins',0,8],1),(['bins',0,9],1),
        (['bins',2,2],10**11),(['bins',2,1],-1),(['bins',0,3],False)]
    for path,value in cases:
        modified=deepcopy(data);edit(modified,path,value)
        try:a.validate(p,modified)
        except ValueError:continue
        raise RuntimeError('not rejected '+repr(path))
    return len(cases)
if __name__=='__main__':print('R56 stopped trace, 3 sensitivity pairs and',run(),'damage tests passed')
