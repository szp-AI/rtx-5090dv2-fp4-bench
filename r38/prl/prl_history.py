"""Share-only scan of an older run with mixed power levels and a missing hashrate.
No hashrate interpolation and no certification of the operating point.
"""
import re,sys,json,collections
from pathlib import Path
from prl_audit import stamp,need,ROW,DIFF,DAY
def historical(source):
    logs=Path(source).read_text('utf-8-sig').splitlines()
    marks=[];rows=[];acc=[];stale=[];reports=[];diff=set();versions=set()
    for line in logs:
        if re.match(r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d',line):
            t=stamp(line);msg=line[19:].strip()
            if msg.startswith('───'):marks.append(t)
            if msg.startswith('INFO new job '):diff.add(int(msg.split('_')[-1]))
            if msg.startswith('accepted '):
                need('GPU 0' in msg and 'diff 9.01 PH' in msg,'share')
                acc.append(t)
            if msg.startswith('stale '):stale.append(t)
        if line.startswith('───') and 'peakminer:' in line:versions.add(line.split('peakminer:')[-1])
        m=ROW.match(line)
        if m:
            rows.append([marks[-1],float(m[1]),int(m[6]),int(m[2])])
            reports.append(marks[-1])
        elif re.match(r'^\s*0\s+RTX 5090 D v2\s+—',line):reports.append(marks[-1])
    need(len(versions)==1 and diff=={DIFF} and marks==reports,'scope')
    need(all(0<b-a<=70 for a,b in zip(marks,marks[1:])),'clock')
    need(rows[0][0]==marks[0] and rows[-1][0]==marks[-1],'endpoints')
    need(sum(marks[0]<t<=marks[-1] for t in acc)==rows[-1][3]-rows[0][3],'share count')
    def sweep(ts):
        events=collections.Counter(ts)
        n=sum(events[t] for t in range(marks[0]+1,marks[0]+DAY+1))
        hi=lo=n
        for i in range(marks[0]+1,marks[-1]-DAY+1):
            n+=events[i+DAY]-events[i]
            hi=max(hi,n);lo=min(lo,n)
        return dict(least=lo,most=hi,max_THS=hi*(DIFF*2**32)/(DAY*10**12),meets=hi*DIFF*2**32>=400*DAY*10**12)
    span=marks[-1]-marks[0]
    return dict(scope='Historical comparison only. Mixed power levels. No imputation of missing device rate.',
      miner_version=versions.pop(),seconds=span,windows=span-DAY+1,reports=len(marks),rate_missing=len(marks)-len(rows),
      max_single_tabled_THS=max(r[1] for r in rows),device_W_over_440=sum(r[2]>440 for r in rows),
      peak_reported_W=max(r[2] for r in rows),accepted=sweep(acc),including_stale=sweep(acc+stale))
if __name__=='__main__':print(json.dumps(historical(sys.argv[1]),indent=2))
