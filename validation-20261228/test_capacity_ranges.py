"""Mutation checks exercise both reconstructions, after bypassing the input digest."""
from pathlib import Path
from copy import deepcopy
import json,subprocess,sys
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import capacity_ranges as cr
def mutations():
    r=['rows',12]
    p=['groups',1]
    h=p+['raw',2,'counters']
    yield ['complete'],False
    yield ['capacity','level'],3
    yield ['plan'],'another'
    yield ['verified_inputs'],17
    yield ['rows',0,'phase'],'warm'
    yield ['rows',11,'tag'],'q0'
    yield r+['slot'],8
    yield r+['index'],5
    yield r+['shared'],29696
    yield r+['words'],4177919
    yield r+['errors'],1
    yield r+['boundaries'],False
    yield r+['include_start'],1
    yield r+['wall_ns'],30404900
    yield r+['inside_ns'],30400000
    yield ['rows',14,'event_ns'],33000000
    yield ['rows',14,'event_ns'],1
    yield ['rows',14,'phase'],'profiled'
    yield ['rows',12+48+16+2,'phase'],'plain'
    yield ['rows',12+48+16+2,'event_ns'],34400000
    yield ['groups',0],{}
    yield p+['manual'],False
    yield p+['passes'],2
    yield p+['dropped'],1
    yield p+['metrics',2],'other'
    yield p+['raw',2,'name'],'x02_free_3_2'
    yield p+['planned',2],'x02_free_3_2'
    yield p+['event_ns',2],1
    yield h+[1],1
    yield h+[0],1
    yield h+[2],2139095041
    yield h+[3],0.25
    yield h+[4],1
    yield h+[4],9007199254740992
def run(folder):
    doc=cr.source(folder)
    good=cr.verify(folder)
    cases=list(mutations())
    for path,value in cases:
        cell=doc
        for k in path[:-1]:cell=cell[k]
        key=path[-1];previous=cell[key]
        cr.check(previous!=value,'no change')
        cell[key]=value
        try:cr.summary(doc)
        except (ValueError,KeyError,IndexError,TypeError):pass
        else:raise AssertionError(path)
        finally:cell[key]=previous
    cr.check(cr.summary(doc)==good,'restored')
    result=deepcopy(good)
    result['history']['off']['0'][0]+=1
    try:cr.verify(folder,result)
    except ValueError:pass
    else:raise AssertionError('false match')
    node_test="""
const {load,replay}=require(process.argv[1]),a=require('node:assert/strict');
const obj=load(process.argv[2]),good=replay(obj);
const mutations=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
for(const [path,value] of mutations){
 let cell=obj;
 for(const key of path.slice(0,-1))cell=cell[key];
 const key=path.at(-1),old=cell[key];a.notDeepEqual(old,value);
 cell[key]=value;
 a.throws(()=>replay(obj),undefined,JSON.stringify(path));cell[key]=old;
}
a.deepEqual(replay(obj),good);
"""
    subprocess.run(['node','--permission','--allow-fs-read='+str(here),'--allow-fs-read='+str(folder),
                    '-e',node_test,str(here/'capacity_ranges.cjs'),str(folder)],check=True,input=json.dumps(cases).encode())
    print('Both replays rejected',len(cases),'mutations')
if __name__=='__main__':run(Path(sys.argv[1]).resolve())
