"""Check the public aggregate, or replay from private numeric sources."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import compare133 as p
from compare133 import need,W,H,K,END,enc,HERE,ROOT
ORDER=['confirmed','accepted','all_replies']
def check(d):
    def num(v):return type(v) is int and 0<=v<2**53
    need(set(d)==set('schema unit day goal wall elapsed steps clock_digest axes histories independent_pool'.split()),'aggregate')
    need((d['schema'],d['unit'],d['day'],d['goal'],d['wall'])==(133,H,W,K,H*END) and
         num(d['elapsed']) and d['independent_pool'] is None and num(d['steps']) and
         len(bytes.fromhex(d['clock_digest']))==32,'limits')
    a=d['axes'];stages=set('restore1 restore2 restore3 switch1 switch2 follow1 three restore_switch switch_follow'.split())
    need(set(a)==stages and set(d['histories'])==set(ORDER),'scopes')
    for k,v in a.items():
        need(set(v)=={'utc','elapsed','utc_actual','left_shift','right_shift'} and
            all(type(x) is int for x in v.values()) and
            min(v['utc'],v['elapsed'],v['utc_actual'])>0,'clock type')
        need(v['elapsed']==v['utc_actual']+v['right_shift']-v['left_shift'],'conversion')
        if k[-1].isdigit():need(v['utc']==v['elapsed']==W,'fixed day')
    for i in ['restore2','restore3','switch2']:
        need(a[i]['left_shift']==a[i[:-1]+str(int(i[-1])-1)]['right_shift'],'no reset')
    for k in ['utc','elapsed','utc_actual']:
        need(a['three'][k]==sum(a['restore'+str(i)][k] for i in (1,2,3)),'duration')
    need(a['restore_switch']['utc']==55713*H and a['switch_follow']['utc']==43434*H,'overlap UTC')
    ref=json.loads((ROOT/'r121/history121.json').read_bytes())
    for j,name in enumerate(ORDER):
        z=d['histories'][name]
        need(set(z)=={'records','utc','margins'} and set(z['utc'])==stages and num(z['records']),'history')
        def old(key):
            row=ref['intervals'][key]
            return (row[2],row[1],row[1]+row[3]+row[4])[j]
        need(z['records']==old('whole') and z['utc']['three']==old('resumed') and
             z['utc']['switch1']==old('new_version') and
             [z['utc']['restore'+str(i)] for i in (1,2,3)]==[old('d'+str(i)) for i in (1,2,3)],'original counts')
        need([r['seconds'] for r in z['margins']]==list(p.ERRORS),'margins')
        before=None
        for r in z['margins']:
            need(set(r)==set('seconds max_width ambiguous peak fewest_ticks fixed'.split()) and
                 num(r['ambiguous']) and r['ambiguous']<=z['records'] and num(r['max_width']) and
                 r['max_width']<W and num(r['fewest_ticks']) and W<r['fewest_ticks']<=d['elapsed'],'uncertainty')
            y=r['peak'];t=r['fixed']
            need(set(y)=={'guaranteed','possible'} and set(t)==stages,'bounds')
            need(all(len(v)==2 and all(map(num,v)) and 1<=v[1]<=d['elapsed']-W+1 for v in y.values()),'coverage')
            need(y['guaranteed'][0]<=y['possible'][0]<K,'shortfall')
            for k,(lo,hi) in t.items():
                need(num(lo) and num(hi) and lo<=hi and (k=='three' or hi<=y['possible'][0]),'fixed bounds')
                if before:need(lo<=before['fixed'][k][0] and hi>=before['fixed'][k][1],'enclosure')
            if before:
                need(y['guaranteed'][0]<=before['peak']['guaranteed'][0] and y['possible'][0]>=before['peak']['possible'][0]
                     and r['fewest_ticks']<=before['fewest_ticks'],'nested windows')
            else:
                need(all(lo==hi for lo,hi in t.values()) and
                     sum(t['restore'+str(i)][0] for i in (1,2,3))==t['three'][0],'zero margin')
            before=r
    for i in range(3):
        a,b,c=[d['histories'][k]['margins'][i] for k in ORDER]
        need(a['fewest_ticks']>=b['fewest_ticks']>=c['fewest_ticks'],'nested records')
        for mode in ('guaranteed','possible'):
            need(a['peak'][mode][0]<=b['peak'][mode][0]<=c['peak'][mode][0],'nested peaks')
    return True
if __name__=='__main__':
    raw=(HERE/'elapsed133.json').read_bytes()
    doc=json.loads(raw)
    need(enc(doc)+b'\n'==raw and check(doc),'canonical')
    if sys.argv[1:]:
        need(len(sys.argv)==5 and sys.argv[1]=='--records','three private inputs')
        need(enc(p.generate(*p.read(*map(Path,sys.argv[2:]))))==enc(doc),'full replay')
    print('R133 hashes and numeric replay passed' if sys.argv[1:] else 'R133 aggregate checks passed')
