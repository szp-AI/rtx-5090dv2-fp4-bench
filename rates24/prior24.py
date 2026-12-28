"""Compare only the 16 normal R38 screening launches per pure K128 layout."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def replay(r38,source):
    sys.path.insert(0,str(source/'occupancy'))
    import warp_bounds
    need(r38.name=='r38','expected the original r38 directory')
    d=warp_bounds.load(r38.parent)
    profile=d['ranges']['tensor']
    need(profile['metrics'][3]=='sm__inst_executed_pipe_tensor.sum','counter name')
    data={}
    batches={}
    for tag,im in d['images'].items():
        g=im['layout']
        if g['qmma']:
            continue
        a,b=g.get('tiles',[4,4])
        n=g['nt']//32
        blocks=d['loaded'][tag]
        grid=g['grid']
        waves=next(i for i in range(1,100) if i*170*blocks>=grid)
        chain=2*g['rounds']*a*b
        need(chain*n*grid==g['omma']==2139095040 and
             chain*n*grid*32768==g['ops']==70093866270720,'work')
        # These two independent counter runs never supply a numerator
        # for any of the four ordinary screening batches.
        counter=[x['counters'][3] for x in profile['raw'] if x['name'].split('_')[1]==tag]
        need(counter==[g['omma']]*2,'tensor sanity')
        rows=[r for r in d['rows'] if r['tag']==tag and r['phase']=='screen']
        keys=[(int(r['key'][0]),r['side']) for r in rows]
        need(keys==[(1,0),(1,1),(2,0),(2,1)] and
             all(r['count']==4 and r['canaries'] and not r['errors'] for r in rows),'batch')
        batches[tag]=[r['wall_ns'] for r in rows]
        data[tag]=[grid,n,a*b,blocks,waves,chain,sum(batches[tag]),sum(r['event_ns'] for r in rows)]
    second=json.loads(subprocess.check_output(['node',HERE/'prior24.cjs',r38],timeout=30))
    need(len(data)==8 and data==second,'R38 independent check')
    ratios={}
    for a,b in [('q0','O16'),('Or4x1s0O1','Or16'),('O8r','O8c')]:
        change=[(x/y-1)*100 for x,y in zip(batches[b],batches[a],strict=True)]
        ratios[b]=dict(reference=a,paired_wall_change_pct=change,
                       pooled_wall_change_pct=(data[b][6]/data[a][6]-1)*100)
    return dict(new_device_run=False,qualification=None,normal_per_arm=16,rows=data,
                comparisons=ratios)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('r38',type=Path)
    ap.add_argument('--source',type=Path,default=HERE.parent)
    args=ap.parse_args()
    print(json.dumps(replay(args.r38.resolve(),args.source.resolve()),indent=2))
