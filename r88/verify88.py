"""Arithmetic checks and optional per-group reconciliation of the CPU replay."""
from pathlib import Path
from hashlib import sha256
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bind88 as b,support88
from bind88 import need,sha,enc,pinned,HERE,MODES,p,R74
TEST='d0a5944d3f49bd4ff972a6aa0502225baa3b9a0fdb8e931ebb342cc24f0e8130'
SUPPORT='d36c9f4b2714ab17d1305f5dd323b51a3ae0491da2192bdfafca51c2ebb3e403'
def check_native():
    v=json.loads(pinned(HERE/'external88.json',TEST))
    need(v['scalar_and_vector'] is True and v['tests']==len(v['cases'])==6 and v['words']==6*49152,'extra shapes')
    for i,r in enumerate(v['cases']):
        need(r['case']==i and r['words']==49152 and 0<=r['zeros']<=49152 and
            -2**21<=r['low']<=r['high']<=2**21 and
            r['low']%16384==r['high']%16384==0,'packed case')
        if i<3:
            val=(2**21,-2**21,0)[i]
            need(r['low']==r['high']==val and r['zeros']==(49152 if i==2 else 0),'extremes')
        else:need(0<r['zeros']<49152,'interior zeros')
    return support88.verify(json.loads(pinned(HERE/'support88.json',SUPPORT)))
def check_doc(doc,mode,segment):
    measured=b.proof(mode,segment)
    expected=dict(scope='cpu_replay',archive=R74,device=False,source=b.sources(),
        checks=dict(negative=499,full_groups=6,scalar_words=401080320),summary=measured)
    need(enc(doc)==enc(expected),'CPU replay statement')
    s=doc['summary']
    need(s['groups']*16==s['shots'] and s['results']==s['shots']*4177920,'results')
    need(sum(s['physical_quartets'])==s['permuted_groups']==2*s['paired_groups'] and
         sum(i*v for i,v in enumerate(s['physical_quartets']))==s['retained_terms']//64,'support')
    need(s['max_abs_quarter_prefix']<2**24 and int(s['conventional_ops'])==p.OPS*s['shots'],'scale')
def reconcile(folder,mode,segment,raw=None):
    seq=b.positions(mode)
    lines=(folder/(mode+'.tsv')).read_text(encoding='ascii').splitlines()
    need(len(lines)*16==len(seq),'ordered log')
    packet_hash=sha256()
    for j,(line,h) in enumerate(zip(lines,segment['pages'],strict=True)):
        side,i=seq[j*16]
        need(line=='%d\t%d\t%d\t%s'%(j,side,i,h),'log')
        if raw is not None:
            page=raw[side][68*i:68*(i+16)]
            need(len(page)==1088,'source page')
            pairs=[(page[m:m+32],page[m+32:m+64]) for m in range(0,1024,64)]
            packet=b.packet(p.PLANS[side],i,pairs,page[-64:-32])
            need(sha(packet)==h and packet[-32:]==page[-32:],'manifest')
            packet_hash.update(packet)
    if raw is not None:need(packet_hash.hexdigest()==segment['record'],'final record')
def main():
    info=check_native()
    supplied=len(sys.argv)>1
    documents={}
    if supplied:
        need(len(sys.argv) in [3,5] and sys.argv[1] in ('--record','--compare'),'arguments')
        folder=Path(sys.argv[2]).resolve(strict=True)
        raw=p.manifests(sys.argv[3:]) if len(sys.argv)==5 else None
    records=b.segments()
    for mode in MODES:
        result=HERE/(mode+'88.json')
        if supplied:
            original=(folder/(mode+'.json')).read_bytes()
            check_doc(json.loads(original),mode,records[mode])
            reconcile(folder,mode,records[mode],raw)
            if sys.argv[1]=='--record':
                with result.open('xb') as f:f.write(original)
            need(original==result.read_bytes(),'source comparison')
        doc=json.loads(result.read_bytes())
        need(enc(doc)+b'\n'==result.read_bytes(),'encoding')
        check_doc(doc,mode,records[mode])
        documents[mode]=doc['summary']
    need(sum(v['tiles'] for v in documents.values())==info['panels']==31105920,'panel count')
    for k in MODES:print(k,documents[k]['groups'],'groups',documents[k]['results'],'words',documents[k]['record'])
    print('CPU replay and archived records only. No new throughput measurement.')
if __name__=='__main__':main()
