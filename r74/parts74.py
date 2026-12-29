"""Transport the exact measured captures as bounded immutable pieces with a public numeric schema."""
from pathlib import Path
import sys,base64,re,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan74 as p,review74 as a
from plan74 import HERE,need,enc,hexof,NS,OPS,W,N
SIZE=114688
TAGS=['pilot','duration']
def digest(x):
    return type(x) is str and re.fullmatch('[a-f0-9]{64}',x) is not None
def clean(doc):
    # Check all data fields before export. Only fixed labels or hex digests can be strings.
    names=set('mode tag series negative kind complete pilot segment end_ns samples checkpoints rechecks client_checks paired_queries seen final_check after_release'.split())
    need(set(doc)==names and doc['mode'] in TAGS and doc['tag']=='late' and doc['kind']=='device','fields')
    need(doc['negative']==26 and doc['complete'] is doc['seen'] is doc['final_check'] is doc['after_release'] is True,'checks')
    need(digest(doc['series']) and (digest(doc['pilot']) if doc['mode']=='duration' else doc['pilot'] is None),'labels')
    seg=doc['segment']
    need(digest(seg['record_hash']) and len(set(seg['page_hashes']))==len(seg['page_hashes'])
        and all(digest(v) for v in seg['page_hashes']),'page summaries')
    allowed=set('start_ns boot_ns drain_ns close_ns end_ns units words errors guards record_hash rows decisions page_hashes'.split())
    need(set(seg)==allowed,'timing keys')
    def numbers(x):
        if type(x) is dict:
            for v in x.values():numbers(v)
        elif type(x) is list:
            for v in x:numbers(v)
        else:need(type(x) in (bool,int,float) and -2**53<x<2**53,'expected measurement')
    for k in names-{'mode','tag','series','kind','pilot','segment'}:numbers(doc[k])
    for k in allowed-{'record_hash','page_hashes'}:numbers(seg[k])
    need(all(type(x) is list and len(x)==14 for x in seg['rows']),'timing fields')
    need(all(type(x) is list and len(x)==2 for k in ['checkpoints','client_checks'] for x in doc[k]),'sequence')
    need(all(type(x) is list and len(x)==10 for x in doc['paired_queries']),'queries')
    need(0<doc['end_ns']<1845*NS,'relative time')
def unpack_data(blob):
    need(len(blob)<20*2**20,'compressed bounds')
    raw=gzip.decompress(blob)
    need(len(raw)<80*2**20,'logical bounds')
    d=json.loads(raw)
    need(enc(d)==raw,'canonical data')
    clean(d)
    return d
def part(tag,i):return f'{tag}{i:02d}.json.gz'
def pack(blob,tag):
    d=unpack_data(blob)
    need(d['mode']==tag,'capture identity')
    pieces=[]
    for i,left in enumerate(range(0,len(blob),SIZE)):
        b=blob[left:left+SIZE]
        record=dict(sequence=i,offset=left,mode=tag,bytes=base64.b64encode(b).decode('ascii'))
        name=part(tag,i)
        payload=gzip.compress(enc(record),compresslevel=6,mtime=0)
        h=p.commit(name,payload)
        pieces.append(dict(name=name,stored=h,raw=hexof(b),length=len(b)))
    return dict(size=len(blob),capture=hexof(blob),logical=hexof(enc(d)),parts=pieces)
def unpack(meta,tag):
    need(tag in TAGS and set(meta)=={'size','capture','logical','parts'} and
        0<meta['size']<20*2**20 and len(meta['parts'])==(meta['size']+SIZE-1)//SIZE,'catalog')
    raw=bytearray()
    for i,rec in enumerate(meta['parts']):
        name=part(tag,i)
        need(rec['name']==name and set(rec)=={'name','stored','raw','length'},'segment label')
        stored=p.pin(HERE/name,rec['stored'])
        need(len(stored)<2*SIZE,'file size')
        v=json.loads(gzip.decompress(stored))
        need(set(v)=={'sequence','mode','offset','bytes'} and v['sequence']==i and
            v['mode']==tag and v['offset']==i*SIZE==len(raw),'sequence')
        b=base64.b64decode(v['bytes'],validate=True)
        need(len(b)==rec['length']==min(SIZE,meta['size']-i*SIZE) and hexof(b)==rec['raw'],'piece')
        raw.extend(b)
    need(len(raw)==meta['size'] and hexof(raw)==meta['capture'],'complete source')
    d=unpack_data(bytes(raw))
    need(d['mode']==tag and hexof(enc(d))==meta['logical'],'type and encoding')
    return bytes(raw)
def store(pilot,duration,refs):
    raw=p.manifests(refs);sources=[Path(f).read_bytes() for f in [pilot,duration]]
    results={};pieces={}
    for tag,b in zip(TAGS,sources,strict=True):
        unpack_data(b)
        stats=a.evaluate(b,raw)
        need(stats['mode']==tag and stats['ready'],'eligible records')
        if tag=='duration':need(stats['pilot']==results['pilot']['source'],'pilot identity')
        results[tag]=stats
    for tag,b in zip(TAGS,sources,strict=True):
        pieces[tag]=pack(b,tag)
        need(unpack(pieces[tag],tag)==b,'upload format')
    print('Catalog',p.commit('catalog74.json',enc(pieces)+b'\n'))
    print('Summary',p.commit('analysis74.json',enc(results)+b'\n'))
    print('Parts',sum(len(x['parts']) for x in pieces.values()))
if __name__=='__main__':
    need(len(sys.argv)==5,'two captures, R40 and R66 reference files')
    store(sys.argv[1],sys.argv[2],sys.argv[3:])
