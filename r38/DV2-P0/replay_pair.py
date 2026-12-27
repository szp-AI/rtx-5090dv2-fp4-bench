"""Independent, stdlib-only audit of the paired trial records, no GPU access."""
import hashlib, json, gzip, random, sys
from pathlib import Path
from collections import Counter
root = Path(__file__).resolve().parent
def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p): return hashlib.sha256((root/p).read_bytes()).hexdigest()
def monitor(observer,complete):
    require(observer['complete'] is complete and observer['seen_self'] and
            observer['script']==sha('paired_local.py'),'watcher')
    checks = observer['samples']
    require(all(x[0]<y[0] for x,y in zip(checks,checks[1:])), 'monitor time')
    require(all(v['limit']==400 and v['C']<65 and v['other_compute']<.5 and
                v['other_engines']<35 for _,v in checks),'occupancy or thermal guard')
    return {'observations':len(checks), 'peak_C':max(v['C'] for _,v in checks),
           'new_mixed_max':max(v['new_mixed'] for _,v in checks),
           'max_other_compute':max(v['other_compute'] for _,v in checks)}
def replay(folder,redo=None):
    def read(key,repeat=False):
        return json.loads(gzip.decompress(((redo if repeat else folder)/(key+'.json.gz')).read_bytes()))
    observer=read('observer-all')
    controller=sha('paired_local.py')
    failed=read('sparse-confirm-failed')
    require(failed['reason']=='invalid engine row' and failed['completed']==1 and
            failed['progress']=={'name':'snake2','seed':193649,'part':'checked_batches'},'interruption')
    out={'first_record':monitor(observer,False),'excluded':'sparse-confirm-failed, both arms discarded'}
    folder2=folder.parent/'batch02'
    def older(k):return json.loads(gzip.decompress((folder2/(k+'.json.gz')).read_bytes()))
    failure=older('sparse-confirm-failed')
    require(failure['reason']=='invalid engine row' and failure['completed']==0 and
        failure['progress']=={'name':'rows4','seed':193649,'part':'checked_batches'},'second interruption')
    older_observer=older('observer-repeat')
    require(older_observer['caller']==sha('repeat_confirm.py'),'second controller')
    out['second_record']=monitor(older_observer,False)
    if redo:
        follow=read('observer-repeat',True)
        require(follow['caller']==sha('guarded_confirm.py') and follow['engine']==sha('check_engine.py'),'repeat caller')
        out['repeat_record']=monitor(follow,True)
        out['repeat_record']['rechecks']=len(follow['rechecks'])
        require(len(set(x['sample'] for x in follow['rechecks']))==len(follow['rechecks']),'duplicate retry')
        for x in follow['rechecks']:
            require(0<x['sample']<len(follow['samples']) and 0<x['wait_ns']<350000000 and
                    x['new_noncompute_rows']>0 and 0<=x['compute_before']<.5 and 0<=x['compute_after']<.5
                    and 0<=x['valid_load_before']<35 and 0<=x['valid_load_after']<35,'PDH recheck')
            z=follow['samples'][x['sample']][1]
            require(round(max(x['valid_load_before'],x['valid_load_after']),4)==z['other_engines'] and
                    round(max(x['compute_before'],x['compute_after']),4)==z['other_compute'],'monitor link')
    require(sha('pair_refs.json')=='f49a16f7744c5471a9468a296da0af28a4c370377836bfe8a30fded8184e60f1','manifest')
    refs=json.loads((root/'pair_refs.json').read_bytes())
    require(sha('pair_cases.py')==refs['source'],'oracle file')
    intervals=[]
    for k,base,batch,ops in [('integer','base160',2,10952166604800),('sparse','rows4',16,4380866641920)]:
        winner=None
        names = list(refs['images'][k])
        require(len(names)==(8 if k=='integer' else 6),'number of kernels')
        result=out[k]={}
        for stage,seeds in [('validate',[800171,900499,542031]),('screen',[900499,542031]),
                            ('steady',[618437]),('confirm',[193649])]:
            isrepeat=(k,stage)==('sparse','confirm')
            if isrepeat and not redo:continue
            d=read(k+'-'+stage,isrepeat)
            require(d['controller']==controller and d['script']==sha('pair_trial.py')
                    and d['complete'] and d['stage']==stage and d['kind']==k and d['selected']==winner
                    and d['images']==refs['images'][k] and d['manifest']==sha('pair_refs.json'),'provenance')
            lo,hi=d['observer']
            checks=(follow if isrepeat else observer)['samples']
            if isrepeat: require(lo==12 and hi==len(checks),'repeat coverage')
            else:intervals.append((lo,hi))
            require(0<=lo<hi<=len(checks),'observer range')
            expected=[]
            for s in seeds:
                order=names[:]
                if stage=='screen':
                    random.Random(s).shuffle(order)
                    order+=order[::-1]
                elif stage=='steady':order=[winner,base]
                elif stage=='confirm':order=[base,winner]
                expected.extend((s,n) for n in order)
            require([(r['seed'],r['name']) for r in d['rows']]==expected,'trial order')
            work,ns=Counter(),Counter()
            verified=timed=launches=last=0
            for r in d['rows']:
                n=r['name']
                g=refs['cases'][k+str(r['seed'])]
                require(r['fault_rejected'] and r['observed']==r['reference']==g['expected'] and
                        r['raw_verified']==g['words'],'output identity')
                verified+=r['raw_verified']
                if stage=='validate':continue
                t=r['wall_ns']
                ends=r['batch_end_ns']
                require(g['ops']==ops and last<=r['start_ns']<r['stop_ns'] and
                        r['stop_ns']-r['start_ns']==t,'clock')
                last=r['stop_ns']
                require(all(0<b-a<10**9 for a,b in zip([0]+ends,ends)) and
                        0<=t-ends[-1]<10**8,'timing gaps')
                if stage=='screen':require(len(ends)==1,'screen')
                else:
                    require(ends[-2]<60*10**9<=ends[-1],'duration')
                    tm=[0]+[a for a,_ in r['telemetry']]+[t]
                    require(all(0<b-a<1500000000 for a,b in zip(tm,tm[1:])),'telemetry gaps')
                    require(all(v['limit']==400 and v['C']<65 and not v['flags']&232
                                for _,v in r['telemetry']),'health')
                count=batch*len(ends)
                require(count==r['launches']==r['all_checked'] and r['operations']==count*ops,'work')
                work[n]+=ops*count
                ns[n]+=t
                timed+=count*g['words']
                launches+=count
            rec=result[stage]=dict(rows=len(expected),precheck_words=verified,
                                     timed_words=timed,launches=launches)
            if stage=='validate':
                require(verified==d['summary']['validated_outputs'],'verification total')
                continue
            rates={n:work[n]/(1000*ns[n]) for n in work}
            best=max((n for n in rates if n!=base),key=rates.get)
            if stage=='screen':
                require(len(set(work.values()))==1,'balance')
                winner=best
            require(winner==d['summary']['candidate'] and rates==d['summary']['synthetic_TOPS'],'rates')
            rec.update(wall_ns=dict(ns),operations=dict(work),tops=rates,change_pct=100*(rates[best]/rates[base]-1))
        result['candidate']=winner
        if k=='sparse' and redo:
            result['may_qualify']=any(all(result[x]['operations'][n]>=3352000*result[x]['wall_ns'][n]
                                         for x in ['steady','confirm']) for n in [winner,base])
    spans=sorted(intervals)
    require(spans[0][0]==12 and all(a[1]==b[0] for a,b in zip(spans,spans[1:]))
            and spans[-1][1]<len(observer['samples']),'coverage')
    out['complete']=bool(redo)
    return out
if __name__=='__main__':
    print(json.dumps(replay(root/'batch01',None if '--partial' in sys.argv else root/'batch03'),indent=2))
