"""Plot numerical correlations from the two acquisitions. Requires Pillow + NumPy.
Fonts default to Microsoft YaHei. Pass regular and bold CJK font paths if needed.
"""
from k780_bridge_audit import signature,score
from k780_cadence_audit import read,np,ROOT
from PIL import Image, ImageFont, ImageDraw
import sys

def plot(fonts):
    paper=Image.new('RGB',(2200,1200),'#f8fafc')
    d=ImageDraw.Draw(paper)
    def text(x,y,s,size=32,bold=False,color='#172d46',anchor='lm'):
        d.text((x,y),s,fill=color,anchor=anchor,font=ImageFont.truetype(fonts[int(bold)],size))
    def rgb(m):
        a=np.array([[37,91,165],[247,248,240],[180,57,31]])
        w=np.nan_to_num(m)
        t=np.stack([np.maximum(-w,0),1-np.abs(w),np.maximum(w,0)],axis=-1)
        result=np.clip(t@a,0,255).astype(np.uint8)
        result[~np.isfinite(m)]=[152,159,171]
        return Image.fromarray(result)
    text(54,60,'K780 与不同矩阵指令的慢段分布',48,True)
    text(55,124,'每个方格表示两个 SM 的慢段指示序列之间的相关系数。每行按该轮 K780 的前两个主轴排序，其他列沿用同一顺序。',28,color='#40536b')
    x=1620
    text(x,51,'−1',26,anchor='rm')
    paper.paste(rgb(np.tile(np.linspace(-1,1,358),(23,1))),(x+13,41))
    text(x+382,51,'+1',26)
    text(x+192,26,'0',22,anchor='mm')
    keys=['watch16','int8','fp4','h16','h32']
    for i,name in enumerate(['K780','INT8','稀疏 FP4','FP16 输入与累加','FP16 输入、FP32 累加']):
        text(314+410*i,198,name,30,True,anchor='mm')
    for row,suffix in enumerate(['A','B']):
        obj=read('bridge'+suffix)
        data={tag:signature(next(x for x in obj['rows'] if x['warps']==8 and x['tag']==tag)) for tag in keys}
        ref=data[keys[0]]
        _,vec=np.linalg.eigh(ref)
        order=np.argsort(np.arctan2(vec[:,-2],vec[:,-1]))
        y=240+434*row
        text(69,y+168,suffix,42,True,anchor='mm')
        for i,(k,m) in enumerate(data.items()):
            cx=314+410*i
            z=m[np.ix_(order,order)]
            panel=rgb(z).resize((340,340),Image.Resampling.NEAREST)
            paper.paste(panel,(cx-170,y))
            label='该轮参考' if i==0 else 'r = %.3f'%score(ref,m)
            text(cx,y+377,label,29,i!=0,anchor='mm')
    d.line((54,1100,2146,1100),fill='#c9d4df',width=2)
    text(54,1144,'展示 A、B 各轮每项的第一次记录。r 比较上三角的 14,365 个 SM 对，不含对角线。完整四次重复及判定阈值见报告。',27,color='#40536b')
    paper.save(ROOT/'k780_bridge.png')

if __name__=='__main__':
    plot(sys.argv[1:3] or ['msyh.ttc','msyhbd.ttc'])
