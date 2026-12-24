"""Verify the published capability query and host-only plans without any driver."""
from pathlib import Path
import json,hashlib

ROOT=Path(__file__).resolve().parent
def load(tag):
    return json.loads((ROOT/('k780_'+tag+'.json')).read_bytes())


def need(test,tag):
    if not test:raise ValueError(tag)


def audit():
    old=load('cap_13.2.23')
    new=load('cap_13.3.35')
    host=load('cap_host')
    need(old['target']==new['target']==host['target'] and '2B8C10DE' in new['target'],'target')
    need(old['api_version']==130200 and new['api_version']==130300,'version')
    need(all(host[k]==v for k,v in new.items()),'host query drift')
    keys={'range','pc_sampling','sass_metrics','pm_sampling'}
    for obj,overall,sku in [(old,'unsupported','unsupported'),(new,'supported','limited_support')]:
        need(obj['init']['code']==obj['deinit']['code']==0,'init/deinit')
        need(set(obj['support'])==keys,'api coverage')
        for info in obj['support'].values():
            need(info['code']==0 and info['isSupported']==overall and info['sku']==sku,'SKU status')
            need(all(info[n]=='supported' for n in ('architecture','sli','vGpu','confidentialCompute','cmp','wsl')),'other flags')
        print(obj['api_version'],overall,sku)
    need(not old['availability'],'old SKU unexpectedly queried')
    for k in ('range','pm_sampling'):
        a=new['availability'][k]
        need(a['code']==0 and a['size']==9232 and a['read']['code']==35 and
             a['read']['detail']=='CUPTI_ERROR_INSUFFICIENT_PRIVILEGES' and 'bytes' not in a,'availability')
    device=load('cap_device')
    need(all(device[k]==v for k,v in host.items() if k!='availability'),'device and host inputs')
    for k in ('range','pm_sampling'):
        info=device['availability'][k]
        need(info['code']==info['read']['code']==0 and info['size']==info['bytes']==9232,'availability read')
        f=info['filtered_host_catalog']
        h=host['unfiltered_host_catalog'][k]
        need(f['count']==h['count'] and f['candidate_names']==h['candidate_names'],'catalog enumeration')
        need(set(f['candidate_config_bytes'])==set(h['candidate_config_bytes']),'same shortlist')
        failed={n for n,v in f['candidate_config_bytes'].items() if not isinstance(v,int)}
        expected={'sm__ops_path_tensor_src_int8.sum','sm__ops_path_tensor_src_fp4_dst_fp32_sparsity_on.sum'}
        need(failed==(expected if k=='range' else set()),'filtered shortlist')
        need(all(f['candidate_config_bytes'][n]=='CUPTI_ERROR_UNKNOWN' for n in failed),'filter result')
        print(k,'configured separately',len(f['candidate_config_bytes'])-len(failed),'failed',sorted(failed))
    plans=load('counter_groups')
    need(plans['filtered'] is False and plans['chip']==host['chip']=='GB202'
         and plans['dll_sha256']==new['dll_sha256'],'host plans')
    for api,n,selected in [('range',4863,13),('pm_sampling',928,10)]:
        rec=host['unfiltered_host_catalog'][api]
        need(rec['code']==rec['list']['code']==rec['close']['code']==0 and rec['count']==n,'catalog size')
        candidates=rec['candidate_config_bytes']
        need(len(candidates)==selected and all(isinstance(i,int) and i>0 for i in candidates.values()),'host metric count')
        sets=plans['schedules'][api]
        need(sets['all']['passes']==4 and set(sets['all']['metrics'])==set(candidates),'all')
        for key,item in sets.items():
            need(set(item['metrics'])<=set(candidates) and item['config_bytes']>0 and item['passes']>0,'metric')
        if api=='range':
            need(sets['joint']['passes']==1 and len(sets['joint']['metrics'])==7,'joint group')
        else:
            singles=[v for k,v in sets.items() if k.startswith('pm_')]
            need(len(singles)==5 and all(v['passes']==1 for v in singles),'PM groups')
            need(set().union(*(v['metrics'] for v in singles))==set(candidates),'PM coverage')
        print(api,n,selected,'host planning only, no performance data')
    for f in sorted(ROOT.glob('k780_cap_*.json')):
        print(f.name,hashlib.sha256(f.read_bytes()).hexdigest())


if __name__=='__main__':audit()
