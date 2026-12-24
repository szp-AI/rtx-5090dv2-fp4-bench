"""Offline accounting model on previously published PM samples, with time-shift controls."""
import k780_pm_audit as p
from pathlib import Path
import numpy as np,gzip,json
obj=json.load(gzip.open(Path(__file__).with_name('k780_pm.json.gz')))
def diagnose(x):
    a,t,f,start=p.axis(x)
    m=x['marker']
    d=np.array(m['ns'])
    left=np.array(m['start'])[:,None]+start
    end=left+np.cumsum(d,axis=1)
    begin=end-d
    keep=(a[:,0]>=left[:170].max())&(a[:,1]<=end[-170:,-1].min())&(f>=.99)
    early=(t>=80000)&(t<350000)&keep
    late=(t>=1500000)&keep
    rate=a[:,6]/np.maximum(a[:,3],1)
    base=np.median(rate[early])
    ctr=a[late,:2].mean(1)
    count=np.zeros(len(ctr))
    slow=np.zeros(len(ctr))
    med=np.median(d)
    for i in range(170):
        l=begin[i::170].ravel();r=end[i::170].ravel()
        k=np.searchsorted(r,ctr,side='right')
        dur=r[k]-l[k]
        hit=(l[k]<=ctr)&(dur>med*1.5)
        count+=hit
        slow+=hit*(1-med/dur)
    loss=1-rate[late]/base
    nshort=d[d<=med*1.5]
    err=abs(loss-slow/170)
    baseline=abs(loss-np.median(loss))
    shifted=[]
    for offset in (-500000,500000):
        target=ctr+offset
        ok=(target>=ctr[0])&(target<=ctr[-1])
        j=np.searchsorted(ctr,target[ok])
        j-=abs(ctr[j-1]-target[ok])<abs(ctr[j]-target[ok])
        valid=abs(ctr[j]-target[ok])<9000
        shifted.append(100*np.median(abs(loss[ok][valid]-slow[j[valid]]/170)))
    return [100*np.median(v) for v in [loss,count/170,slow/170,loss-slow/170,abs(loss-slow/170)]]+[len(nshort)/d.size*100, np.percentile(nshort,10)/1000, np.percentile(nshort,90)/1000,np.median(d[d>med*1.5])/1000,100*baseline.mean(),100*err.mean(),100*np.median(baseline)]+shifted

p.check(obj)
print('PM drop %, slow SM %, predicted drop %, signed / absolute median error pp,')
print('regular %, P10 / P90 regular us, P50 slow us, MAE constant vs model,')
print('median absolute errors (constant, -500us, +500us), by launch and median.')
for tag in ['int8','fp4','h16','h32','watch16']:
    rows=[x for x in obj['captures']['count']['rows'] if x['tag']==tag and x['grid']==170]
    r=np.array([diagnose(x) for x in rows])
    for i,row in enumerate(list(r)+[np.median(r,axis=0)]):
        print(tag, i if i<3 else 'median',' '.join(f'{v:.3f}' for v in row))
