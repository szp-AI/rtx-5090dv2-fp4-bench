"""Read paired performance-counter summaries conservatively.
Missing telemetry never becomes a zero, an idle judgment or a detected gain.
Each boundary with a fault in either reading invalidates all four load fields.
"""
BASIC='k error_ns elapsed_ns span_ns main_a rest_a main_b rest_b'.split()
KEYS='invalid other_code nonfinite negative new_bad main_bad peer_bad elsewhere_bad'.split()
EXTRA=[s+'_'+key for s in 'ab' for key in KEYS]
def need(ok):
    if not ok:raise ValueError('paired data invariant')
def decode(rows,expected,detailed):
    need(type(expected)is int and expected>0 and type(detailed)is bool)
    sizes=[0,0,0,0]
    totals=[[0]*8 for _ in range(2)]
    valid=[];rejected=[];last=-1;count=0;longest=run=0;lost=set()
    main=[0,0]
    for row in rows:
        k=count;count+=1
        need(len(row)==(24 if detailed else 8))
        i,delay,t,span=row[:4]
        need(all(type(v)is int for v in row[:4]) and i==k and abs(delay)<5*10**9 and
            (k or t==0) and t>last and span>=0)
        last=t+span
        which=0
        if detailed:
            for side in range(2):
                z=row[8+side*8:16+side*8]
                need(all(type(v)is int and 0<=v<=2**32-1 for v in z))
                n=sum(z[:4])
                need(n==sum(z[5:]) and z[4]<=n and (i>0 or not z[4]))
                if n:
                    which+=1<<side
                    main[side]+=int(z[5]>0)
                    for j,v in enumerate(z):totals[side][j]+=v
        sizes[which]+=1
        if which:
            need(all(v is None for v in row[4:8]))
            run+=1;longest=max(longest,run);rejected.append(k)
            for p in ((k-1)//6,k//6):
                if 0<=p and 6*p+6<expected:lost.add(p)
        else:
            need(all(type(v)is int and 0<=v<10**11 for v in row[4:8]))
            valid.append(tuple(row[:8]));run=0
    need(count==expected and len(valid)+len(rejected)==expected and sizes[0]==len(valid))
    info=dict(boundaries=count,mask_counts=sizes,invalid=len(rejected),longest=longest,
        reasons=totals,main_affected=main,periods_touched=len(lost))
    return valid,info
