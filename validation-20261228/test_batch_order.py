"""Cross-batch regression tests and an optional tighter, device-free check."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from test_pipeline import graph,dual,MS
from stream_protocol import need,read,rows_ok
from stream_review import ordered_streams

def trace(high):
    data=[]
    for k in range(32):
        start=k*21*MS
        data.append([start,start+150000,start+200000,start+300000,start+62*MS,
                     start+62200000,start+62500000,500000,20*MS,2*MS if k%2 else high])
    return data

def nominal(rows):
    """Compute the least slack at a receipt deadline, with no time allowances."""
    up=core=down=0
    margin=None
    need(len(rows)>0,'empty queue')
    for row in rows:
        a,b,c=row[7:]
        up=max(row[1],up)+a
        core=max(max(core,up)+b,down-c)
        down=core+c
        diff=row[4]-down
        margin=diff if margin is None else min(diff,margin)
    return margin

def boundary():
    checks=[]
    for high in (21*MS,25199981,25199982,26092815,26092816,26200000,26347910,26347911,30*MS):
        data=trace(high);elapsed=data[-1][6]
        rows_ok(data,'pilot',elapsed)
        passing=[]
        for n in (16,17,32):
            verdicts=[]
            for i in range(len(data)-n+1):
                chunk=data[i:i+n]
                valid=graph(chunk)
                checks.append(([chunk,elapsed],valid))
                verdicts.append(valid)
            passing.append(all(verdicts))
        need(passing==[high<26347911,high<26092816,high<25199982],'threshold')
        if high==26200000:
            need(all(graph(data[i:i+16]) for i in range(17)),'isolated groups')
            need(not graph(data[:17]),'cross-group read order')
        if high==21*MS:
            need(nominal(data)>0,'legal overlap')
            ordered_streams(data)
    dual('schedule',checks)
    return len(checks)

def witness(folder):
    data=read(folder/'times.json.gz')
    doc=read(folder/'run.json.gz')
    rows_ok(data,'duration',doc['elapsed_ns'])
    ordered_streams(data)
    slack=nominal(data)
    need((len(data),slack)==(57568,89001),'unexpected nominal margin')
    return slack

if __name__=='__main__':
    if len(sys.argv)==1: print('Synthetic ordered-transfer checks:',boundary())
    else:
        need(len(sys.argv)==2,'one trace directory')
        print('Nominal host margin (ns):',witness(Path(sys.argv[1])))
