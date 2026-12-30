"""Synthetic markup and arithmetic cases, no network."""
from pathlib import Path
import sys,json
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
import market as m,scaling as sc,check_market as other

def require(flag):
    if not flag:raise AssertionError
def table(legacy=False,unit='TH/s',cells=True,state='1 confirmed',rate='281.6'):
    hdr=m.HEADER[:]
    row=['label','Public model','10de:2b8c',state,'','2210','','405','n/a','270','265',rate,'1043','1063',
         '2.24.0','drop_me','day']
    hdr[11]=unit
    if legacy:
        hdr.insert(3,'Mode')
        row.insert(3,'normal')
    if not cells:del row[7]
    return ('<table><tr>'+''.join('<th><b>'+x+'</b></th>' for x in hdr)+'</tr><tr>'+
        ''.join('<td>'+x+'</td>' for x in row)+'</tr></table>')
def parse(doc):
    more,rows=m.parse(doc)
    require(not more and len(rows)==1 and 'drop_me' not in rows[0])
    x=m.entry(rows[0])
    other.verify(doc,[x],'10de:2b8c')
    return x
def refuse(f):
    try:f()
    except (ValueError,KeyError,TypeError):return 1
    raise AssertionError('bad fixture accepted')
def main():
    n=0
    for state,flag in [('1 confirmed',False),('✓Verified',True),('Unverified',False)]:
        a=parse(table(state=state));b=parse(table(True,state=state))
        require(a==b and a['speed']==281.6 and a['marked_verified'] is flag and a['limit']==270 and a['watts']==265)
        require('drop_me' not in json.dumps(a))
    for doc in [table(unit='GH/s'),table(legacy=True,unit='MH/s'),table(cells=False),table(legacy=True,cells=False),
        table(rate='NaN'),table(rate='-1'),table(rate='0'),table().replace('W drawn','W limit'),
        table().replace('2.24.0','?'),table().replace('270','n/a'),table().replace('Core lock','Core offset')]:
        n+=refuse(lambda:parse(doc))
    for f in ['https://oc.peakminer.org/browse?gpuModel=RTX+5090+D+V2','https://example.org/']:
        try:m.collect(f,'10de:2b8c',pages=0)
        except ValueError as why:
            require('explicit version scope' in str(why));n+=1
        else:raise AssertionError('missing version filter')
    src=json.loads((base/'scaling.json').read_bytes())
    raw=src['source']
    require(src==sc.make(raw))
    for bad in [[],[[[270,260,2810]]],[[[270,260,2810],[400,395,2810]]],
            [[[270,260,2810],[270,260,2810]]],[[[260,260,2810],[270,-1,2810]]],
            [[[260,260,2810],[270,269,True]]]]:
        n+=refuse(lambda:sc.make(dict(raw,groups=bad)))
    # An ideal linear case, a constant case and a tie in absolute error.
    for speed,better,tie in [(2000,0,0),(1000,1,0),(1500,0,1)]:
        g=[[[100,99,1000],[200,99,speed]]]
        q=sc.tests({'groups':g})['all']
        require(q['drawn']=={'n':0} and q['limit']['unchanged_better']==better and q['limit']['equal']==tie)
    # One setting, three limits, one missing clock, a different offset.
    a=['2.24.0',200,195,2010,0,2000,None,405,None,None]
    d=[a,a[:1]+[230]+a[2:],a[:1]+[240]+a[2:],a[:5]+[None]+a[6:],a[:6]+[10]+a[7:]]
    z=sc.extract(dict(dv2=d,std=[]));y=sc.tests(z)
    require(y['all']['limit']['n']==3 and y['extremes']['limit']['n']==1)
    n+=refuse(lambda:sc.extract(dict(dv2=d+[a],std=[])))
    print('Checked two table formats, analytical controls and',n,'invalid inputs')
if __name__=='__main__':main()
