"""Second parser for the visible, numeric, public profiles only."""
from html.parser import HTMLParser
import re
from decimal import Decimal
class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows=[];self.cells=None;self.tokens=None;self.h=[]
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.cells=[]
        if tag in ('th','td'):self.tokens=[]
    def handle_data(self,s):
        if self.tokens is not None:self.tokens.append(s)
    def handle_endtag(self,tag):
        if tag in ('th','td') and self.tokens is not None:
            if tag=='th':self.h.append(' '.join(''.join(self.tokens).strip().replace('↓','').replace('↑','').split()))
            else:self.cells.append(''.join(self.tokens).strip())
            self.tokens=None
        if tag=='tr' and self.cells is not None:
            if self.cells:self.rows.append(self.cells)
            self.cells=None
def verify(doc,rows,pci):
    p=Rows();p.feed(doc);p.close()
    other=[]
    def number(x):
        if x in ('n/a','auto','','—','-'):return None
        v=Decimal(x.replace('−','-').replace(',',''))
        if not v.is_finite():raise ValueError('invalid')
        return float(v)
    for one in p.rows:
        row=dict(zip(p.h,one,strict=True))
        if row['Device id'].lower()!=pci:continue
        data={'core':'Core lock','mem':'Mem lock','core_offset':'Core ±','mem_offset':'Mem ±',
              'mV':'mV','limit':'W limit','watts':'W drawn','speed':'TH/s'}
        q={key:number(row[header]) for key,header in data.items()}
        q.update(version=row['Version'],marked_verified=bool(re.search(r'\bVerified\b',row['State'],re.I)))
        other.append(q)
    if rows!=other:raise ValueError('different profile or rate')

