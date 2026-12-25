"""Regenerate the transfer graph and 480 per-launch predictions. Python + NumPy."""
from k780_tailstudy_audit import read,subset,basis,dataset,predict,MODES,np,ROOT,need
import csv

h=read('handoff')
o=read('tailstudy','616659a1136ded13bb63dd2cef8ad00e732ab914a95fdeb3a1666b13ad018f01')
old=sum((subset(h['rows'],p) for p in MODES),[])
tr=np.array([i for i,x in enumerate(old) if x['rep']<5])
records=[(a,b['seed'],x) for a in 'AB' for b in o['batches'] if b['arm']==a
         for x in b['rows']]
dataset0=dataset(old+[t[2] for t in records],basis(read('historyB')['rows']))
test=np.arange(40,520)
pr,_=predict(dataset0,tr,test)
cut=716.47232
with (ROOT/'k780_predictions.csv').open('w',encoding='ascii',newline='') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['arm','seed','prime','rep','inv','treated_us','all_sm_us','paired_us','lead_us','cuda_k780_us',
                     'slow','last_sm_segments_at_100','single_us','dual_us','train_median_us','nearest5_us'])
    for j,(arm,seed,x) in enumerate(records):
        i=j+40
        writer.writerow([arm,seed,x['prime'],x['rep'],x['inv'],
                         *[round(dataset0[k][i],6) for k in ('treated','allsm','event','lead')],
                         round(dataset0['split'][i],6) if arm=='B' else '',
                         int(dataset0['treated'][i]>cut),dataset0['progress'][i],*np.round(pr[:,j],6)])

actual=dataset0['split'][280:]
pred=pr[:,-240:]
idx=actual.argsort()
slow=dataset0['treated'][280:]>cut
need(np.array_equal(slow,actual>cut) and slow.sum()==19,'stratum mismatch')
navy='#15283c'
gray='#526a82'
teal='#007968'
red='#b04126'
v=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 600" width="1200" height="600" role="img">',
   '<title>K780 event forecasts at 100 microseconds, 240 held-out launches</title>',
   '<rect width="1200" height="600" fill="#f7f9fb"/>',
   '<g font-family="Segoe UI, DejaVu Sans, sans-serif" fill="'+navy+'">']
def text(x,y,s,n=16,color=navy,weight=400,align='start'):
    v.append(f'<text x="{x}" y="{y}" font-size="{n}" fill="{color}" font-weight="{weight}" text-anchor="{align}">{s}</text>')
def box(x,y,w,h,fill):
    v.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')
text(40,39,'RTX 5090 D v2    /    400 W LIMIT    /    K780    /    GROUP B',15,teal,700)
text(40,86,'The slowest launches still finish later than predicted',34,navy,700)
text(40,120,'240 new CUDA event timings, sorted by observed duration. The model only sees progress through 100 µs.',18,gray)
box(36,150,730,374,'#ffffff')
box(784,150,380,374,'#ffffff')
text(57,182,'Duration (µs)',16,gray,600)
for x,label,color in [(300,'Measured',navy),(472,'Nearest 5 prediction',teal)]:
    box(x,171,13,9,color)
    text(x+22,182,label,16,color,600)
X=lambda i:111+626*i/239
Y=lambda y:467-(y-200)*.21
box(round(X(220.5)),211,51,256,'#fff0e9')
for val in range(200,1401,200):
    y=round(Y(val))
    box(109,y,631,1,'#dfe6ed')
    text(95,y+5,val,14,gray,400,'end')
for j,i in enumerate(idx):
    for n,c,r in [(pred[-1,i],teal,2.2),(actual[i],red if slow[i] else navy,2)]:
        need(180<n<1420,'plot bounds')
        v.append(f'<circle cx="{X(j):.2f}" cy="{Y(n):.2f}" r="{r}" fill="{c}" opacity="0.85"/>')
for i in (1,60,120,180,240):text(round(X(i-1)),492,i,14,gray,400,'middle')
text(809,183,'Mean absolute error (µs)',20,navy,700)
for x,s,c in [(963,'All',gray),(1050,'Usual',gray),(1142,'Slow',red)]:
    text(x,232,s,16,c,600,'end')
for i,label in enumerate(['100 µs','40 + 100','Median','Nearest 5']):
    y=273+43*i
    if i==3:box(800,y-27,350,40,'#e6f6ef')
    col=teal if i==3 else navy
    text(810,y,label,16,col,600)
    for x,group in zip((963,1050,1142),(np.ones(240,bool),~slow,slow)):
        text(x,y,f'{abs(pred[i,group]-actual[group]).mean():.2f}',16,col,600 if i==3 else 400,'end')
text(810,458,'221 usual launches',16,gray)
text(810,486,'19 slow launches above 716.47 µs',16,red,600)
text(39,560,'A lower prediction error does not increase throughput. The last 19 measurements include every slow launch.',17,navy,500)
text(39,585,'The cutoff uses the final treated marker. Group B has the same split with the CUDA event duration.',14,gray)
v.extend(['</g>','</svg>'])
(ROOT/'k780_forecasts.svg').write_bytes(('\n'.join(v)+'\n').encode('utf8'))
