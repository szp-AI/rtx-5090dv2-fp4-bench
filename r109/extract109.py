"""Join two fixed sessions to R90 locally, then discard timestamps and exact clock labels."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import sys,gzip,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r90').is_dir() else HERE.parent/'release'
R90='c84f9def11bb5548e0e50e68318a3a367dac105e8214d651cc9c208c46491094'
BASE='bde7fab23e10f5221aeadbbc28f63525ece204135b3b7a6a53144d49e9146d67'
def need(t,why):
    if not t:raise ValueError(why)
def sha(b):return sha256(b).hexdigest()
def enc(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def load_old():
    folder=ROOT/'r90';index=(folder/'SHA256SUMS').read_bytes()
    need(sha(index)==R90,'archive list')
    for item in index.decode('ascii').splitlines():
        h,k=item.split('  ')
        need(k==Path(k).name and sha((folder/k).read_bytes())==h,'published parent')
    sys.path.insert(0,str(folder))
    import audit90
    return audit90
def compressed(path,expected=None):
    buf=gzip.decompress(path.read_bytes())
    if expected:need(sha(buf)==expected,'closed projection')
    return json.loads(buf)
def anonymous(sets):
    # Equal labels denote the same value in the two sessions. Only ranks survive.
    grid=[{v:i for i,v in enumerate(sorted({r[k] for table in sets for r in table}))} for k in range(4)]
    def rows(table):
        counts=Counter(tuple(grid[k][r[k]] for k in range(4))+(r[4],) for r in table)
        return [[*key,val] for key,val in sorted(counts.items())]
    return [rows(table) for table in sets]
def project(parent,series,follow):
    r=load_old()
    parts=r.validate(compressed(parent,r.SNAPSHOT))
    raw=series.read_bytes();need(sha(raw)==BASE,'initial record')
    closed=json.loads(raw);more=compressed(follow)['add']
    zero=closed[0]['reports'][0][0]-r.LOCAL
    need(more[2]['a']==zero+r.CHANGE and more[2]['miner_version']=='v2.24.0','switch')
    versions=['v2.23.0','v2.24.0'];codes=['accepted','stale','invalid','ERROR']
    seconds=r.END-r.CHANGE;need(seconds==37515,'fixed exposure')
    cuts=[seconds,parts[54]['reports'][-1][0]-r.CHANGE]
    result=[]
    for stop in cuts:
        groups=[];receipts=[]
        for j,(k,s) in enumerate([(51,closed[-1]),(54,more[2])]):
            ref=parts[k];left=r.CHANGE-(1-j)*r.DAY;right=left+stop
            need(ref['v']==versions[j] and ref['a']==s['a']-zero<=left<right<=ref['z']<=s['z']-zero,'exposure')
            events=[[u-zero,codes.index(name)] for u,name in s['events'] if u-zero<=ref['z']]
            need(events==ref['events'],'events')
            data=s['reports'][:len(ref['reports'])]
            need(len(data)==len(ref['reports']),'headers')
            current=[]
            for i,(v,w) in enumerate(zip(data,ref['reports'],strict=True)):
                t,y,a,b,c,fan,pwr,mem,sm,mv=v
                rate=None if y is None else round(10*y)
                n=s['report_prefix'][i]
                need(w==[t-zero,n,n,a,b,rate],'both projections')
                if not left<t-zero<=right:continue
                need(type(rate) is int and 0<rate<10000 and abs(y*10-rate)<1e-8,'positive display')
                need(mem==13801 and fan==57 and all(type(x) is int and x>0 for x in (sm,pwr,mv,c)),'shared levels')
                current.append([sm,pwr,mv,c,rate])
            bins=Counter(x for t,x in events if left<t<=right)
            need(sum(x==0 and left<t<=right for t,x in events[:ref['reports'][-1][2]])==bins[0],'receipt support')
            groups.append(current)
            receipts.append([bins[i] for i in range(4)])
        result.append(dict(seconds=stop,events=receipts,histograms=anonymous(groups)))
    return dict(baseline=R90,versions=versions,memory_MHz=13801,fan_percent=57,
      keys=['core_MHz','reported_W','mV','temperature_C'],observed_only=True,pool_reconciled=False,
      arms=result)
if __name__=='__main__':
    need(len(sys.argv)==5 and sys.argv[1] in ('--verify','--write'),'supply R90 projection, numeric history and follow-up')
    obj=project(*map(Path,sys.argv[2:]))
    out=HERE/'counts109.json'
    if sys.argv[1]=='--write':
        with out.open('xb') as file:file.write(enc(obj)+b'\n')
    need(out.read_bytes()==enc(obj)+b'\n','projection')
    print('R90 same-memory spans',[(s['seconds'],s['events']) for s in obj['arms']],sha(out.read_bytes()))
