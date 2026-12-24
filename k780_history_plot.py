"""CPU-only plot of 20 paired-mask launches per comparison."""
from pathlib import Path
import argparse
import numpy as np
from k780_history_audit import read,detail


def plot(path):
    o=read('handoff')
    out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 742" width="1120" height="742">',
         '<title>First 8192 K entries of K780 after two previous workloads</title>',
         '<rect width="1120" height="742" fill="#ffffff"/>',
         '<g font-family="Arial,Helvetica,sans-serif" fill="#142b40">']
    def label(x,y,s,size=15,bold=400,anchor='start',color='#142b40'):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{bold}" '
                   f'text-anchor="{anchor}" fill="{color}">{s}</text>')
    label(36,44,'Which SMs ran slowly in the next kernel?',29,700)
    label(37,76,'RTX 5090 D v2    /    400 W limit    /    85 SMs per group    /    1.6 ms requested before switching to K780',17)
    palette=['#edf1f5','#c4def6','#ab3361','#006c67']
    for x,color,name in zip((37,280,540,792),palette,
            ('Scalar first, ≤200 µs','Matrix first, ≤200 µs','Scalar first, >200 µs','Matrix first, >200 µs')):
        out.append(f'<rect x="{x}" y="98" width="20" height="16" rx="2" fill="{color}"/>')
        label(x+29,112,name,15)
    for row,tag in enumerate(('int8','fp4')):
        m,slow,us,*_=detail(o,tag)
        top=179+row*255
        title='INT8' if tag=='int8' else 'Sparse FP4'
        label(37,top-23,title+' versus scalar FFMA',20,700)
        label(995,top-22,'SLOW COUNTS',13,700,'middle')
        mask=m.astype(int)+2*slow.astype(int)
        for j,col in enumerate(palette):
            y,x=np.nonzero(mask==j)
            steps=''.join(f'M{72+int(a)*4.8:.1f} {top+int(b)*9}h4.4v8h-4.4z' for b,a in zip(y,x))
            if steps:out.append(f'<path fill="{col}" d="{steps}"/>')
        for i in [0,4,9,14,19]:
            label(57,top+8+i*9,str(i+1),13,400,'end','#526579')
        for i in (0,40,80,120,169):
            label(74+4.8*i,top+199,str(i),13,400,'middle','#526579')
        label(995,top+30,'Matrix first',15,400,'middle')
        label(995,top+58,f'{int((slow&m).sum())} / 1700',22,700,'middle','#006c67')
        label(995,top+107,'Scalar first',15,400,'middle')
        label(995,top+135,f'{int((slow&~m).sum())} / 1700',22,700,'middle','#526579')
    label(480,662,'SM identifier, sorted numerically',15,700,'middle')
    label(37,695,'Each row is a launch. Consecutive pairs exchange the two groups. The same 170 SMs are observed repeatedly.',15)
    label(37,719,'Slow means the first 8192 K entries inside the instrumented K780 stage took more than 200 µs. No pool work.',15)
    out.append('</g></svg>')
    with path.open('x',encoding='utf8',newline='\n') as f:
        f.write('\n'.join(out)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    plot(p.parse_args().output)
