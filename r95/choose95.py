"""Compare instruction paths before testing a device. Static choices only."""
from pathlib import Path
import sys,json,gzip
from fractions import Fraction as F
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from layout95 import HERE,need,sha,enc,ARMS,inputs,piece
import bound95 as proof,factory95 as f,flow95 as g
BINS={'a60':28,'a61':261,'a64':124,'a69':314,'c61':76,'c69':172}
GROUPS=[('',f.params),('mix-',f.extra),('next-',f.transfer)]
def load():
    data=[];codes={}
    for prefix,cases in GROUPS:
        sub=json.loads((HERE/(prefix+'build95.json')).read_bytes())
        tr=json.loads(gzip.decompress((HERE/(prefix+'traces95.json.gz')).read_bytes()))
        need([q['case'] for q in sub]==cases() and set(tr)=={h for q in sub for h in q['loop_sha256']},'inventory')
        for h,body in tr.items():
            need(sha('\n'.join(body).encode('ascii'))==h and codes.setdefault(h,body)==body,'loop text')
        data.extend(sub)
    return data,codes
def footprint(info):
    items=sorted(info,key=lambda v:v['distinct_inputs'])
    n=sum(v['warps']*v['ops'] for v in items)
    total=lambda k:sum(v['warps']*v[k] for v in items)
    return dict(min_spacing=min(v['gap'] for v in items),matrix=n,extra=sum(total(k) for k in ['moves','padding','control']),
        distinct_inputs=total('distinct_inputs'),copies=total('moves'),adjacent=[sum(v['warps']*v['adjacent'][i] for v in items) for i in range(2)],
        register_renames=total('renames'),min_slots=min(v['slots'] for v in items),under8=total('under8'),deviation=total('deviation'))
def simulate():
    catalog,paths=load()
    metrics=[g.replay(r,paths) for r in catalog]
    headline=[footprint(row) for row in metrics]
    expected=proof.proof()['layout']['arms']
    for i,(d,r) in enumerate(zip(headline,catalog)):
        need(d['distinct_inputs']==expected[r['case'][0]]['total'][4] and d['matrix']==192*r['case'][2],'cost model')
    need(len({r['cubin_sha256'] for r in catalog[:192]})==192,'distinct first builds')
    # First keep a large circular gap. Then prefer fewer nonmatrix
    # positions per matrix update, fewer registers, and lower index.
    def best_key(i):
        t=headline[i]
        return -t['min_spacing'],F(t['extra'],t['matrix']),catalog[i]['registers'],i
    selected={k:min((i for i in range(192) if catalog[i]['case'][0]==k),key=best_key) for k in ('a60','a64')}
    def wide(i):
        v=[v for v in metrics[i] if v['distinct_inputs']==48]
        need(len(v)==1 and v[0]['warps']==2,'3 by 8')
        return v[0]
    for k in (61,69):
        target='a'+str(k);control='c'+str(k)
        indices=range(192,312) if k==61 else range(312,316)
        winners=[i for i in indices if wide(i)['gap']==24]
        need([catalog[i]['case'][1] for i in winners]==['mix57','mix59','mix69','mix71'],'perfect spacing')
        selected[target]=min(winners,key=lambda i:(wide(i)['moves']+wide(i)['padding'],i))
        selected[control]=f.params().index([target,'col',32,'plain','-O1'])
        old=wide(selected[control]);new=wide(selected[target])
        need((old['moves'],new['moves'],old['padding'],new['padding'],old['gap'],new['gap'])==(173,7,2,2,10,24),'change')
    need(selected==BINS,'fixed choice')
    arms={}
    for k,i in BINS.items():
        t=catalog[i];st=metrics[i]
        def without_jump(h):return sha(enc(paths[h][:-1]))
        arms[k]=dict(index=i,case=t['case'],image=t['cubin_sha256'],ptx=t['ptx_sha256'],source=t['unit_sha256'],
            registers=t['registers'],summary=headline[i],paths=st,no_branch=[without_jump(h) for h in t['loop_sha256']])
    pairs={}
    for k in ('61','69'):
        lhs=arms['a'+k];rhs=arms['c'+k]
        a=lhs['summary'];b=rhs['summary']
        need(lhs['registers']==rhs['registers'] and a['matrix']==b['matrix']==6144 and b['extra']-a['extra']==332,'matched counts')
        pairs[k]=dict(copies_saved=332,iterations=2048,positions_per_job=332*2048*170,
            static_slots=[6144+b['extra'],6144+a['extra']],
            same_except_last_branch=len(set(lhs['no_branch'])&set(rhs['no_branch'])))
    trials=[]
    for lo,hi in [(0,192),(192,312),(312,316),(0,316)]:
        cells=catalog[lo:hi]
        unique=lambda key:len({v[key] for v in cells})
        trials.append(dict(builds=len(cells),source=unique('unit_sha256'),images=unique('cubin_sha256'),
            distinct=len({h for r in cells for h in r['loop_sha256']}),loops=sum(len(v['loops']) for v in cells),
            matrix=sum(v['mma'] for r in cells for v in r['loops']),
            regs=[fn(v['registers'] for v in cells) for fn in [min,max]],spill_bytes=0,
            spacing=sorted(Counter(v['min_spacing'] for v in headline[lo:hi]).items()),
            static_summary=sha(enc(headline[lo:hi])),chains_sha256=sha(enc(metrics[lo:hi]))))
    return dict(choices=arms,pairs=pairs,counts=trials,device=False,continuous=None)
def stored():
    return json.loads((HERE/'selection95.json').read_bytes())
def compile_picks(folder):
    c,t=load();s=stored()['choices']
    images={}
    for k,(d,b,paths) in zip(BINS,f.build(folder,[c[i]['case'] for i in BINS.values()]),strict=True):
        need(d==c[BINS[k]] and sha(b)==s[k]['image'],'recompile')
        need([t[h] for h in d['loop_sha256']]==paths,'same loops')
        need(enc(g.replay(d,t))==enc(s[k]['paths']),'same dependencies')
        images[k]=b
    return images
def main():
    if len(sys.argv)==3:
        need(sys.argv[1]=='--rebuild','compiler command')
        print('Compiler matches',list(compile_picks(Path(sys.argv[2]))));return
    need(sys.argv[1:] in ([],['--write']),'options')
    z=simulate();raw=enc(z)+b'\n';file=HERE/'selection95.json'
    if sys.argv[1:]==['--write']:
        with file.open('xb') as f:f.write(raw)
    need(file.read_bytes()==raw,'selection')
    print('Selected',list(z['choices']),sha(raw))
    print(z['counts'][-1])
    print(z['pairs'])
if __name__=='__main__':main()
