"""Local, read-only, numeric PeakMiner Pearl transcript extraction.

Argument 1 is a directory of the configured application's own *.log files.
Nothing is sent anywhere. Keep the resulting relative time series private.
Pass UTC inclusive lower and upper bounds in whole seconds. Use only a
bundle of sessions for the same host, same algorithm and same difficulty.
"""
from datetime import datetime,timezone
from pathlib import Path
import argparse,bisect,gzip,hashlib,json,re
DATE=re.compile(r'^20\d\d-\d\d-\d\d \d\d:\d\d:\d\d')
VERSION=re.compile(r'^───.*peakminer:v(\d+\.\d+\.\d+)\s*$')
RATE=re.compile(r'^\s*0\s+RTX 5090 D v2\s+([\d.]+ TH/s|—)\s+(\d+)\s*/\s*(\d+)\s+([0-9]+)°C\s+([0-9]+)%\s+([0-9]+)W\s+([\d.]+ GH/W|—)\s+([0-9]+)MHz\s+([0-9]+)MHz\s+([0-9]+)mV')
HIT=re.compile(r'accepted\s+GPU 0\s+lat (\d+)ms\s+diff 9\.01 PH\s+effort (\d+|\d+(?:\.\d+)?k)%')
def require(x,s):
    if not x:raise ValueError(s)
def stamp(s):
    return int(datetime.fromisoformat(s[:19]).replace(tzinfo=timezone.utc).timestamp())
def load(source,start,until):
    data=source.read_bytes()
    if not data.endswith(b'\n'):data=data.rpartition(b'\n')[0]
    raw=data.decode('utf-8-sig').splitlines()
    first=next((stamp(s) for s in raw if DATE.match(s)),None)
    if first is None or first<start or first>until:return
    prev=-1;reports=[];receipts=[];jobs=[];versions=[];head=None;clock=None
    for i,line in enumerate(raw):
        if DATE.match(line):
            t=stamp(line)
            if t>until:break
            require(prev<=t,'backwards time')
            prev=t
            s=line[19:].strip()
            if s.startswith('INFO new job '):
                require(s.rsplit('_',1)[-1]=='2097152','nonstandard job difficulty')
                jobs.append(t-start)
            elif s.startswith('───'):head=i;clock=t
            elif s.startswith('accepted '):
                m=HIT.fullmatch(s)
                require(m and jobs,'unrecognized receipt or missing job')
                # The 'k' suffix loses precision. Do not treat that field as exact.
                effort=None if m[2].endswith('k') else int(m[2])
                receipts.append([t-start,'ok',int(m[1]),effort])
            elif s.startswith(('stale ','invalid ','reject ','rejected ')):
                name='stale' if s.startswith('stale ') else 'invalid'
                require('GPU 0' in s,'unrecognized outcome')
                m=re.search(r'\blat (\d+)ms\b',s)
                receipts.append([t-start,name,None if not m else int(m[1]),None])
            elif s.startswith('ERROR '):
                kind='closed' if 'connection' in s.lower() and 'closed' in s.lower() else 'error'
                receipts.append([t-start,kind,None,None])
        elif (ver:=VERSION.match(line)):
            versions.append(ver[1])
        elif (m:=RATE.match(line)):
            require(head is not None and 0<i-head<=10,'unpaired hardware report')
            rate=None if m[1]=='—' else round(10*float(m[1].split()[0]))
            reports.append([clock-start,rate,*map(int,m.group(2,3,4,5,6,8,9,10))])
            head=None
    require(prev>=first and len(versions)==len(reports) and len(set(versions))<=1,'version/report mismatch')
    require(not receipts or jobs,'unassigned share')
    require(reports or not receipts,'unversioned outcomes')
    ok=[t for t,k,_,_ in receipts if k=='ok']
    invalid=[t for t,k,_,_ in receipts if k=='invalid']
    require(all(0<b[0]-a[0]<=70 and a[2]<=b[2] and a[3]<=b[3] for a,b in zip(reports,reports[1:])),'counter order/gap')
    prefixes={(0,0)}
    good=wrong=0
    for _,kind,*_ in receipts:
        good+=kind=='ok'
        wrong+=kind=='invalid'
        prefixes.add((good,wrong))
    for t,_,n,bad,*_ in reports:
        require((n,bad) in prefixes,'incompatible cumulative counters')
        for vec,h in ((ok,n),(invalid,bad)):
            require(bisect.bisect_left(vec,t)<=h<=bisect.bisect_right(vec,t),'unmatched counter')
    return dict(first=first-start,last=prev-start,version=versions[0] if versions else None,
                jobs=jobs,reports=reports,outcomes=receipts)
def parse(folder,start,until,pad=None):
    parts=[v for p in folder.glob('*pearlhash*') if p.is_file() and not p.is_symlink() and (v:=load(p,start,until))]
    parts.sort(key=lambda v:v['first'])
    require(parts and parts[0]['first']==0,'lower bound must match first timestamp')
    require(all(a['last']<=b['first'] for a,b in zip(parts,parts[1:])),'overlap')
    z=dict(schema='peakminer-numeric-1',unit=2**53,parts=parts)
    if pad is not None:
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import fixed_time as fixed
        z['binding']=fixed.bind(z,start,pad.read_bytes().hex())
        fixed.require_plan(z['binding'],start,*fixed.OFFSETS)
    return z
def dump(d,path):
    raw=json.dumps(d,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode('ascii')
    with path.open('xb') as f:f.write(gzip.compress(raw,compresslevel=6,mtime=0))
    return hashlib.sha256(raw).hexdigest()
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('folder',type=Path)
    a.add_argument('start',type=stamp)
    a.add_argument('until',type=stamp)
    a.add_argument('out',type=Path)
    a.add_argument('--seal',type=Path)
    p=a.parse_args()
    d=parse(p.folder,p.start,p.until,p.seal)
    print('sessions',len(d['parts']),'input bytes checksum after filtering',dump(d,p.out))
