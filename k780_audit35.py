"""Read-only replay of R35. No NVML or CUDA context. Run with Python 3.12 and NumPy."""
from k780_run35 import (TAGS,QSEEDS,SEEDS,N,D,IM,order,cpu,digest,q35,edge35,qcase,estimate,
                         scalar_ref,units,read,BASE,S)
from k780_pack35 import decode
import numpy as np
import json,gzip,lzma,sys,hashlib,math
from pathlib import Path
R=D/'raw'
G=D/'gate'
def load(n,p=R):
    return json.loads(gzip.decompress((p/(n+'.json.gz')).read_bytes()))
def panel(j):
    rows=load('panel'+str(j))
    payload=lzma.decompress((R/f'panel{j}.xz').read_bytes())
    for x in rows:
        if x['tag']=='bare':
            yield x,None
            continue
        n=int.from_bytes(payload[:4],'little')
        a=decode(payload[4:4+n],x['shape'])
        assert digest(a.tobytes())==x['sha256']
        payload=payload[4+n:]
        yield x,a.astype('i8')
    assert not payload
def blocks(x,a):
    sm=a[0,0,:,0]
    mode=x['mode']
    calc=(sm>=0) if mode==0 else (sm%2==mode-1) if mode in (1,2) else (sm<0)
    return sm,calc
def summary_stats(a):
    return np.percentile(a,[0,25,50,75,100]).tolist() if len(a) else []

from k780_fine35 import plan,source
F=D/'fine'
def fine():
    rows=load('fine',F)
    assert [(x['tag'],x['loops'],x['salt']) for x in rows]==list(plan())
    for start in range(0,len(rows),8):
        block=lzma.decompress((F/f'fine{start}.xz').read_bytes())
        for x in rows[start:start+8]:
            n=int.from_bytes(block[:4],'little')
            a=decode(block[4:4+n],x['shape'])
            assert digest(a.tobytes())==x['sha256']
            assert x['got']==cpu.sha(scalar_ref(x['loops']*512*32,x['tag']=='f32')[:5440])
            yield dict(**x,mode=3,rep=0),a.astype('i8')
            block=block[4+n:]
        assert not block

def gaps(x,a):
    ids,t,clk=a
    first=0 if x['tag']=='anchor' or a.shape[1]==513 else 1
    sm,calc=blocks(x,a)
    z=np.sort(t[first:].ravel())
    out=[]
    for k in np.flatnonzero(np.diff(z)>100000):
        u,v=z[k:k+2]
        cross=(t[:-1]<=u)&(t[1:]>=v)
        near=np.any(cross,axis=0)
        live=near.any(axis=1)
        covered=len(np.unique(sm[live]))
        active=len(np.unique(sm[live&calc]))
        dt=np.diff(t,axis=0)[cross]
        dc=np.diff(clk,axis=0)[cross]
        freq=float(np.median(dc/dt)) if len(dt) else None
        per=32*8*(4 if first==0 else x['rep'])
        complete=int((t[1+first:,calc,:]<=u).sum())*per
        missing=int((near&calc[:,None]).sum())*per
        phase=int(round(u/412000))
        out.append(dict(start=u/1e3,end=v/1e3,us=(v-u)/1e3,sm=covered,tensor_sm=active,paths=int(near.sum()),
            cycle_GHz=freq,phase=phase,residual=u/1e3-phase*412,match=bool(phase>0 and abs(u-412000*phase)<=2000),
            prior_omma_per_sm=complete/170,unresolved_per_sm=missing/170,
            prefix_us=float(t[first].min()/1000)))
    return out


def passed(x):
    assert x['errors']==0 and x['passed'] and x['got']==x['expected'] and x['words']>0
def group(rows):
    gs=[r['blanks'] for r in rows]
    e=sum(gs,[])
    return dict(launches=len(rows),affected=sum(bool(t) for t in gs),
        count=len(e),all170=sum(x['sm']==170 for x in e),
        matches=sum(x['match'] for x in e),matches170=sum(x['match'] and x['sm']==170 for x in e),
        first_matches=sum(t[0]['match'] for t in gs if t),
        first_starts=[t[0]['start'] for t in gs if t],event_us=np.median([r['event_ns'] for r in rows])/1e3,
        median_step_us=np.median([r['median_step_us'] for r in rows]),
        early=np.median([r['early'] for r in rows]),tensor_sms=sorted(set(r['tensor_sms'] for r in rows)),
        crossing_GHz=summary_stats([z['cycle_GHz'] for z in e if z['cycle_GHz'] is not None]))
def add_trace(x,a,name,j):
    sm,calc=blocks(x,a)
    assert np.all(a[0]==sm[None,:,None]) and len(set(sm))==170
    t=a[1];c=a[2]
    assert (np.diff(t,axis=0)>=0).all() and (np.diff(c,axis=0)>0).all()
    step_start=1 if t.shape[0]==34 else 0
    assert t.min()==0 and np.max(c[0])==0
    return dict(name=name,j=j,sm=len(set(sm)),tensor_sms=len(set(sm[calc])),
                event_ns=x['event_ns'],early=x.get('early',0),begin_us=t[step_start].min()/1e3,
                median_step_us=np.median(np.diff(t[step_start:],axis=0))/1e3,blanks=gaps(x,a))
def images(folder):
    m=load('manifest',folder)
    assert (m['limit'] if 'limit' in m else m['power_limit'])==400 and m['sm']==170 and m['driver']=='595.79'
    images=m['images']
    assert m['seeds']==SEEDS and m['qseeds']==QSEEDS
    assert len(set(x['text_sha256'] for x in images.values()))==len(images)
    assert len(set(x['cubin_sha256'] for x in images.values()))==len(images)
    for k,v in images.items():
        assert v['stores']==v['loads']==0
        if k in IM:assert all(v[t]==w for t,w in IM[k].items())
        if k in ['i32','f32']:assert not any('MMA' in u for u in v['sites'])
        if folder==F:assert v['unit_sha256']==digest(source(k=='f32').encode())
        assert v['resident_ctas']==(1 if folder==F or v['kind']=='k' else 3)
    return images
def verify_gate(full):
    checks=load('checks',G)
    assert len(checks)==205 and [x['tag'] for x in checks[:2]]==['q16','q0']
    for x in checks:passed(x)
    assert checks[0]['got']==checks[1]['got']==read('original_layout_gold.json')['spec']['outputs'][0][1]
    assert checks[0]['inputs']==checks[1]['inputs'] and checks[0]['words']==checks[1]['words']==4177920
    assert [dict(**x['case'],output=x['got']) for x in checks[2:]]==read('edge_gold.json')['rows']
    data=load('q',G)
    z=data['rows']
    assert not data['enabled'] and len(data['checks'])==24
    assert [(x['tag'],x['j']) for x in data['checks']]==[(tag,j) for tag in ['q16','q0'] for j in range(12)]
    assert [(x['tag'],x['j'],x['k']) for x in z]==[(tag,j,k) for tag,n in [('q16',5),('q0',3)] for j in range(12) for k in range(n)]
    for x in data['checks']+z:
        passed(x)
        assert x['words']==4177920 and x['pre'][1]['limit']==x['post']['limit']==400
        assert x['inputs']==data['checks'][x['j']]['inputs'] and x['got']==data['checks'][x['j']]['got']
    for x in z:
        assert min(x['event_ns'],x['end']-x['start'])>=10000000
        assert all(x[k]==v for k,v in q35.totals(x['tag'],32768).items())
    if full:
        assert len(q35.test()['negative_tests'])==8
        for j,s in enumerate([None]+QSEEDS):
            (_,m),out=qcase(s)
            item=checks[0] if j==0 else data['checks'][j-1]
            assert m['inputs']==item['inputs'] and cpu.sha(out)==item['got']
        for j,(lab,(_,m),out) in enumerate(edge35.fixtures()):
            x=checks[2+j]
            assert lab==x['case'] and m['inputs']==x['inputs'] and cpu.sha(out)==x['got']
        print('CPU references verified for q layout, 12 long inputs and C2',flush=True)
    report=dict(c2_words=sum(x['words'] for x in checks[2:]),checks=len(checks),q5=False)
    for tag in ('q16','q0'):
        y=[x for x in z if x['tag']==tag]
        ops=sum(x['ops'] for x in y)
        ns=sum(x['end']-x['start'] for x in y)
        report[tag]=dict(windows=len(y),seconds=ns/1e9,wall=ops/ns/1000,
            event=ops/sum(x['event_ns'] for x in y)/1000,
            wall_range=summary_stats([x['ops']/(x['end']-x['start'])/1000 for x in y]),
            event_ms=summary_stats([x['event_ns']/1e6 for x in y]),
            raw_instruction_rate=sum(x['omma']+x['qmma'] for x in y)/ns/170,
            mean_post_W=float(np.mean([x['post']['W'] for x in y])),
            mean_post_clock=float(np.mean([x['post']['clock'] for x in y])))
    assert data['gate']==report['q16']['wall']<2189
    return report
def verify_trace(full):
    config=load('pilot')['config']
    trails=[]
    for j,seq in enumerate(order()):
        pairs=list(panel(j))
        assert [x['name'] for x,a in pairs]==seq
        if full:
            xs,ys,_=cpu.sparse(SEEDS[j+1],1024)
            seed_ref=list(map(cpu.sha,xs))
        for x,a in pairs:
            passed(x)
            assert x['pre'][1]['limit']==x['post']['limit']==400
            assert x['seed']==SEEDS[j+1] and x['j']==j
            assert [x[k] for k in ['rep','loops','mode','lead']]==(config[x['name']]+[8,0,0,0][len(config[x['name']]):])
            if full:assert x['inputs']==seed_ref
            if x['tag'] in ('anchor','bare'):
                if full:assert x['got']==cpu.sha(ys[0])
                assert x['ops']==1020*128*64*128*4*1024
            if a is None:continue
            ids,mask=blocks(x,a)
            assert int(mask.sum())==x['active_ctas']
            if x['name'] in ('even','odd'):assert x['tensor_sms']==85 and x['active_ctas']==255
            base=x['tag']=='anchor'
            if not base:
                assert len(ids)==510 and all(n==3 for n in np.unique(ids,return_counts=True)[1])
                assert x['ops']==int(mask.sum())*128*64*128*4*256*x['rep']
                steps=x['loops']*32*32*(x['rep'] if x['mode']==0 else 1)+x['lead']*32
                want=scalar_ref(steps,x['tag']=='f32')
                if x['mode'] in (1,2):want=np.where(np.repeat(mask,128),scalar_ref(0),want)
                assert x['side']==cpu.sha(want)
                if full:
                    expected=np.full(ys[0].shape,0xa5a5a5a5,'<u4')
                    if x['tag']=='paced':
                        expected[:510]=np.where(mask[:,None,None],ys[0][:510]*(x['rep']/4),0).astype('<f4').view('<u4')
                    assert x['got']==cpu.sha(expected)
            rate=estimate(a[1][(0 if base else 1):,mask,:])*256*(4 if base else x['rep'])
            assert abs(rate-x['early'])<1e-10
            trails.append(add_trace(x,a,x['name'],j))
    for x,a in fine():
        assert x['pre'][1]['limit']==x['post']['limit']==400
        trails.append(add_trace(x,a,'fine_'+x['tag'],x['j']))
    assert len(trails)==192
    return {tag:group([v for v in trails if v['name']==tag]) for tag in dict.fromkeys(x['name'] for x in trails)},trails
def power(folder):
    v=load('power',folder)
    assert not v['errors'] and v['energy_calls']==2 and not v['valid_energy']
    assert v['start'][1]['limit']==v['end'][1]['limit']==400
    dm=np.array([r.split() for group in v['dmon'] for r in group['lines'] if r.strip() and not r.startswith('#')])
    return dict(dmon_n=len(dm),dmon_W=summary_stats(dm[:,1].astype(int)),energy_calls=2)
def calc(full):
    m=images(R)
    assert m==images(G)
    extra=images(F)
    assert len({x['cubin_sha256'] for x in [*m.values(),*extra.values()]})==12
    for tag,s,*_ in units():assert digest(s.encode())==m[tag]['unit_sha256']
    hashes={f.relative_to(D).as_posix():digest(f.read_bytes()) for folder in (F,G,R) for f in sorted(folder.iterdir()) if f.is_file()}
    gate=verify_gate(full)
    groups,events=verify_trace(full)
    first=[r['blanks'][0] for r in events if r['blanks']]
    later=[b for r in events for b in r['blanks'][1:]]
    since=[b['start']-a['end'] for r in events for a,b in zip(r['blanks'],r['blanks'][1:])]
    pilot=load('pilot')
    assert len(pilot['rows'])==21
    for x in pilot['rows']:
        passed(x)
        assert x['pre'][1]['limit']==x['post']['limit']==400
    follow=dict(first_n=len(first),first_matched=sum(b['match'] for b in first),later_n=len(later),
                later_matched=sum(b['match'] for b in later),from_previous_end_us=since,
                initial_unchanged_q5_projection=min(gate['q0']['wall']*16/11,gate['q16']['wall']*16/5))
    return dict(gate=gate,power={f.name:power(f) for f in (F,G,R)},groups=groups,events=events,files=hashes,follow=follow)
def norm(v):
    if isinstance(v,dict):return {k:norm(x) for k,x in v.items()}
    if isinstance(v,list):return [norm(x) for x in v]
    if isinstance(v,np.integer):return int(v)
    if isinstance(v,(float,np.floating)):return round(float(v),8)
    return v


def svg(values):
    import xml.etree.ElementTree as ET
    ink='#142337';muted='#526983';green='#027664';blue='#2058b5';orange='#c64920'
    a=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1240 944" width="1240" height="944">',
       '<title>R35 • 170 SM progress marker gaps at 400 W</title>',
       '<desc>Each dot is the last progress mark before a gap longer than 100 microseconds. Independent scalar-only kernels also have gaps.</desc>',
       '<rect width="1240" height="944" fill="#f4f7fb"/>','<g font-family="Arial,Helvetica,sans-serif">']
    def line(x,y,X,Y,c,w=1,dash=''):
        a.append(f'<path d="M{x:.2f} {y:.2f} L{X:.2f} {Y:.2f}" stroke="{c}" stroke-width="{w}" {dash}/>')
    def txt(x,y,s,c=ink,h=16,b=400,align='start'):
        a.append(f'<text x="{x}" y="{y}" fill="{c}" font-size="{h}" font-weight="{b}" text-anchor="{align}">{s}</text>')
    def dot(x,y,c,fill,label):
        a.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4.3" stroke="{c}" stroke-width="1.5" fill="{fill}"><title>{label}</title></circle>')
    txt(32,45,'R35    /    Long gaps also occur with zero Tensor work',ink,30,700)
    txt(34,77,'RTX 5090 D v2    •    400 W limit    •    time from first in-kernel mark, µs    •    each gap exceeds 100 µs',muted,18)
    a.append('<rect x="24" y="100" width="1192" height="558" rx="15" fill="white"/>')
    txt(48,137,'Test condition',muted,16,600)
    txt(1148,137,'Runs with a gap',muted,15,600,'middle')
    z=lambda t:232+t*835/2300
    for j in range(6):
        t=412*j
        txt(round(z(t)),137,str(t),green,16,600,'middle')
        line(z(t),150,z(t),592,'#73a79d',1.2,'stroke-dasharray="4 4"')
    labels=[('anchor','R34 probe'),('full','Full FP4'),('middle','FP4 + INT32'),('half','Half rate'),('even','Even SMs'),('odd','Odd SMs'),('prefix','INT32 prefix'),('i32','INT32'),('f32','FP32'),('fine_i32','INT32 fine'),('fine_f32','FP32 fine')]
    for i,(k,name) in enumerate(labels):
        y=171+40*i
        col=blue if i<7 else orange
        txt(48,y+5,name,col,16,600)
        v=values['groups'][k]
        txt(1148,y+5,str(v['affected'])+' / '+str(v['launches']),ink,16,500,'middle')
        line(z(0),y,z(2300),y,'#dfe6ef')
        for row in values['events']:
            if row['name']!=k:continue
            for g in row['blanks']:
                desc="{} #{}   {:.3f} µs   length {:.3f} µs   {} SMs".format(k,row['j'],g['start'],g['us'],g['sm'])
                h=z(g['start'])
                # Stagger along the vertical axis only. Never jitter the time coordinate.
                pos=(row['j']%12 if k.startswith('fine') else row['j'])%6
                dot(h,y+(pos-2.5)*4.8,col,col if g['sm']==170 else 'white',desc)
    dot(54,624,blue,blue,'All');txt(68,630,'All 170 SMs',muted)
    dot(221,624,blue,'white','Subset');txt(235,630,'Fewer SMs',muted)
    txt(400,630,'Vertical guides every 412 µs. Overlapping dots are possible. Counts include all runs.',muted)
    a.append('<rect x="24" y="680" width="1192" height="240" rx="15" fill="white"/>')
    txt(48,721,'Same input, different work before the first gap',ink,23,700)
    txt(48,752,'Batch 11    /    recorded OMMA per SM plus one unfinished chunk per crossing warp',muted,16)
    for i,(k,label) in enumerate([('full','Full FP4'),('prefix','INT32 prefix')]):
        row=next(u for u in values['events'] if u['name']==k and u['j']==11)
        g=row['blanks'][0];x=g['prior_omma_per_sm'];y=x+g['unresolved_per_sm'];yy=802+58*i
        txt(48,yy+5,label,blue,17,600)
        line(234,yy,234+2*x/1000,yy,blue,16)
        line(234+2*x/1000,yy,234+2*y/1000,yy,'#9cb8eb',16)
        txt(862,yy+6,f'{x:,.0f} – {y:,.0f}',ink,16,600)
        txt(1168,yy+6,"{:.3f} µs".format(g['start']),green,17,600,'end')
    txt(48,900,'Progress estimates from markers. These are not hardware instruction issue counters.',muted,15)
    body='\n'.join(a+['</g></svg>',''])
    ET.fromstring(body)
    return body

if __name__=='__main__':
    if not __debug__:raise ValueError('assertions required')
    result=norm(calc('--inputs' in sys.argv))
    for name,val in [('summary.json',json.dumps(result,indent=2,allow_nan=False)+'\n'),('gaps.svg',svg(result))]:
        if '--export' in sys.argv:(D/name).write_bytes(val.encode())
        else:assert (D/name).read_text('utf8')==val,name
    print('R35 OK',len(result['events']),'instrumented launches',len(result['files']),'files')
