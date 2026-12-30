"""Read local PRL files, retaining only numerical evidence for a frozen period.

Only a relative, numeric projection is saved. Do not publish that private file.
"""
import sys, re, gzip
from pathlib import Path
from datetime import datetime, timezone
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from audit90 import END, enc, need, validate, digest
# Times used to select the same observation period in an existing log.
def second(text):return int(datetime.fromisoformat(text[:19]).replace(tzinfo=timezone.utc).timestamp())
START=re.compile(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\s*(.*)')
CARD=re.compile(r'^\s*0\s+RTX 5090 D v2\s+(?:(\d+(?:\.\d)?) TH/s|\u2014)\s+(\d+)\s*/\s*(\d+)\s+\d+\u00b0C\s+\d+%\s+\d+W\s+')
VERSION=re.compile(r'^.*?peakminer:\s*(v2\.(?:22\.7|23\.0|24\.0))\s*$')
CODES={'accepted':0,'stale':1,'invalid':2,'rejected':2,'reject':2,'ERROR':3}
def extract(raw,zero):
    lines=raw.decode('utf-8-sig').splitlines()
    t=next((second(m[1])-zero for s in lines if (m:=START.fullmatch(s))),None)
    if t is None or t < -60 or t > END:return
    a=last=t;ver=None;ev=[];rows=[];jobs=0;mark=None;pending=None
    for s in lines:
        if (m:=START.fullmatch(s)):
            t=second(m[1])-zero
            need(last<=t,'backwards log')
            last=t
            desc=m[2].strip()
            if desc.startswith('\u2500'*3):
                need(mark is None,'orphaned report')
                mark=[t,len(ev)]
            elif desc.startswith('INFO new job '):
                need(desc.endswith('_2097152'),'difficulty')
                jobs+=1
            elif (w:=desc.split()) and w[0] in CODES:
                code=CODES[w[0]]
                if code==0:
                    need(jobs>0 and re.search(r'\bGPU 0\b',desc) and re.search(r'\bdiff 9\.01 PH\b',desc),'share origin')
                ev.append([t,code])
            else:need(not w or w[0] in ('TIP','WARN','INFO'),'unknown log event')
        elif 'peakminer:' in s:
            m=VERSION.fullmatch(s)
            need(mark is not None and pending is not None and m and ver in (None,m[1]),'version')
            ver=m[1]
            rows.append(mark+pending)
            mark=pending=None
            if rows[-1][0]>END:break
        elif (m:=CARD.match(s)):
            need(mark is not None and pending is None,'card header')
            rate=None if m[1] is None else int(m[1].split('.')[0])*10+(int(m[1][-1]) if '.' in m[1] else 0)
            pending=[len(ev),int(m[2]),int(m[3]),rate]
        else:need('RTX 5090' not in s,'card row')
    if not rows:
        need(not ev and mark is None and (a,last,jobs) in ((334152,334167,1),(673687,673687,0)),'no receipts in log-only opening')
        return (a,last)
    need(ver and mark is None and jobs,'log completeness')
    return dict(a=a,z=last,v=ver,events=ev,reports=rows,jobs=jobs)
def capture(folder,zero):
    parts=[];empty=[]
    for f in folder.glob('*pearlhash*'):
        if not f.is_file():continue
        q=extract(f.read_bytes(),zero)
        if q is None:continue
        if type(q) is tuple:empty.append(q)
        else:parts.append(q)
    need(sorted(empty)==[(334152,334167),(673687,673687)],'openings')
    d=dict(schema='R90-local',parts=sorted(parts,key=lambda q:q['a']))
    validate(d)
    return d
def main():
    need(len(sys.argv)==5 and sys.argv[1]=='--read','--read FOLDER PRIVATE.json.gz FIRST_REPORT_UTC')
    out=Path(sys.argv[3])
    q=capture(Path(sys.argv[2]),second(sys.argv[4]))
    raw=enc(q)
    with out.open('xb') as f:f.write(gzip.compress(raw,mtime=0))
    need(gzip.decompress(out.read_bytes())==raw,'read back')
    print(len(q['parts']),'reporting sessions. Numeric projection only. Keep it private.',digest(raw))
if __name__=='__main__':main()
