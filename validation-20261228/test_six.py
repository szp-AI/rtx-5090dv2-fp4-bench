"""Public aggregate, source and mutation checks for the six-fragment layouts."""
from pathlib import Path
import sys,copy,json,re,base64
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import six_build as b,six_route as route,six_study as s,six_compare as c
from stream_protocol import sha,encode,read,need
def no(fun,*args):
    try:fun(*args)
    except (ValueError,KeyError,AssertionError,IndexError,TypeError):return 1
    raise RuntimeError('corruption accepted')
def public():
    doc=read(s.FROZEN);alt=read(c.RAW);anchors=read(here/'six_route.json')
    need(s.proof(doc['details'])==doc and c.matched(alt['details'],doc)==alt,'static summaries')
    require=read(here/'six_numeric.json')
    need(anchors['threads']==32768 and anchors['words']==786432 and anchors['negative']==20 and
         require['matches']==50135040 and require['ops']==doc['work'],'address and arithmetic records')
    count=0;plans=b.cases()
    refs={m:(here/('six_'+m+'.cu')).read_bytes().decode('ascii') for m in 'hv'}
    for key,params in plans.items():
        m=params['m'];text=b.source(refs[m].split('\nextern "C"')[0],**params)
        need(sha(text.encode('ascii'))==doc['details'][key][0],'all source hashes')
        if not key.startswith('control_'):need(route.common(text,params)==refs[m],'routing identity')
    for i,(m,width,h,d,ptx) in enumerate(anchors['records']):
        src=refs[m]
        need(sha(src.encode('ascii'))==h and sha(route.changed(src,m,width).encode('ascii'))==d and len(ptx)==64,'source transformation')
        need(width==64<<(i%4) and m=='hv'[i//4],'shape')
    for m in 'hv':
        p=plans[m+'_012345_64']
        for param,value in [('o','001245'),('o','01234a'),('w',3),('m','z'),('u',0),('mode','copy'),('cap',1),('guard','xxx')]:
            count+=no(lambda:b.source(refs[m],**dict(p,**{param:value})))
        src=refs[m];bad=src.replace('op(d[0]','op(d[1]',1)
        count+=no(route.common,bad,p)
        for j,v in [(4,75),(5,4),(9,12),(12,5),(15,[[6,4]])]:
            t=copy.deepcopy(doc['details']);t[m+'_012345_64'][j]=v
            count+=no(s.proof,t)
        for j,v in [(0,'0'*64),(1,'0'*64),(6,12),(9,4),(14,9),(15,[[6,4]])]:
            t=copy.deepcopy(alt['details']);t[m+'_012345_64'][j]=v
            count+=no(c.matched,t,doc)
    return count
def cache(folder):
    row,raw,txt=read(folder/'batch-036.json.gz')['h_012345_64']
    obj=base64.b64decode(raw)
    count=0
    for text in [txt.replace('Function : orbit','Function : wrong',1),txt.replace('sm_120a','sm_100a'),
                 txt.replace('/*0000*/','/*0010*/',1),txt.replace('/* 0x','/* 0xf',1),txt[:len(txt)//2]]:
        count+=no(s.listing,obj,text,row)
    for index in (0,len(obj)//2,len(obj)-1):
        x=bytearray(obj);x[index]^=1
        count+=no(s.listing,bytes(x),txt,row)
    return count
if __name__=='__main__':
    print('Verified all sources and both settings, rejected',public(),'bad inputs')
    if len(sys.argv)>1:print('Rejected',cache(Path(sys.argv[1])),'cache changes')
