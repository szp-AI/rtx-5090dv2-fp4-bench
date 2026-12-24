"""Recalculate every score from operation counts and raw CUDA event intervals. No GPU needed."""
from pathlib import Path
from statistics import median
from math import isclose
from collections import defaultdict
import json
import sys


def audit(path):
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    rows=data['rows']
    groups=defaultdict(list)
    for row in rows:
        if 'rounds' in row:
            warps=data['SMs']*row['blocks_per_sm']*data['threads']//32
            k=128 if row['sparse'] else 64
            ops=warps*row['rounds']*data['unroll']*2*16*8*k
            if row['ops']!=ops or not 0<row['block_span_ms']<=row['ms']+0.01:
                raise ValueError('Inconsistent operation count or clock')
            if not isclose(row['block_span_TOPS'],ops/row['block_span_ms']/1e9):
                raise ValueError('Inconsistent secondary timer')
            detail=f"{row['chains']}c {row['fmt']} x{row['rounds']}"
        else:
            ops=2*data['M']*data['N']*data['K']*row.get('reuses',1)
            if row['max_abs_error']!=0:
                raise ValueError('Nonzero error reported')
            detail=(f"reused x{row['reuses']}" if 'reuses' in row
                    else f"32x{row['width']} depth={row['depth']}")
        if not 0<row['ms'] or not isclose(row['effective_TOPS'],ops/row['ms']/1e9):
            raise ValueError('Inconsistent TOPS')
        groups[('sparse ' if row['sparse'] else 'dense ')+detail].append(row)
    if not data['checks'] or not all(x['limit_W']==400 for x in data['checks']):
        raise ValueError('Check power-limit samples')
    print(f"\n{path.name}: {len(rows)} samples")
    print('Group                         n  median     max  pooled >=3352 longest_hit_ms')
    for key,entries in groups.items():
        scores=[r['effective_TOPS'] for r in entries]
        hit=[r['ms'] for r in entries if r['effective_TOPS']>=3352]
        pooled=sum(r['ms']*r['effective_TOPS'] for r in entries)/sum(r['ms'] for r in entries)
        print(f"{key:28s} {len(scores):2d} {median(scores):7.2f} {max(scores):7.2f} "
              f"{pooled:7.2f} {len(hit):6d} {max(hit,default=0):.6f}")
    return rows


if __name__=='__main__':
    base=Path(__file__).resolve().parent
    paths=([Path(p) for p in sys.argv[1:]] if sys.argv[1:] else
           [base/(name+'.json') for name in ('repeat','duration','compare','resident','longer','gemm')])
    rows=[r for path in paths for r in audit(path)]
    print('\nTotal:',len(rows),'timed launches,',round(sum(r['ms'] for r in rows),4),'ms in event intervals.')
