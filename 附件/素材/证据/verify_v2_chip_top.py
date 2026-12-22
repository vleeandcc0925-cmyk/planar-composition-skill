import subprocess, json, numpy as np
FF = r'ffmpeg'
VID = r'13442240269518547.mp4'
W,H=1440,1080
p = subprocess.run([FF,'-v','error','-i',VID,'-vf',r'select=eq(n\,35)','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'], capture_output=True)
f = np.frombuffer(p.stdout,np.uint8).reshape(H,W,3).astype(np.float64)
def hexof(c): return '#%02X%02X%02X'%tuple(int(round(v)) for v in c)
out={}
# 在上方胶囊左下端找色点：逐个小方框报中位色
for name,(x0,y0,x1,y1) in {
  '点候选A':(850,122,882,152),
  '点候选B':(840,112,890,162),
  '胶囊中部':(880,80,930,120),
  '胶囊右上端':(940,55,975,90),
  '胶囊外背景':(700,60,780,120),
}.items():
    reg=f[y0:y1,x0:x1].reshape(-1,3)
    out[name]={'中位色':hexof(np.median(reg,axis=0)),'最暗像素':hexof(reg[np.argmin(reg.sum(axis=1))]),'最亮像素':hexof(reg[np.argmax(reg.sum(axis=1))])}
# 胶囊内最暗连通块：在胶囊大致范围内找比胶囊底色暗 25 以上的像素
x0,y0,x1,y1=830,45,990,165
reg=f[y0:y1,x0:x1]
lum=reg.sum(axis=2)/3
med=np.median(lum)
m=lum<med-20
ys,xs=np.where(m)
out['胶囊内暗像素']={'胶囊亮度中位':round(float(med),1),'暗像素数':int(m.sum()),
  '包围盒':[int(xs.min())+x0,int(ys.min())+y0,int(xs.max())+x0,int(ys.max())+y0] if m.sum() else None,
  '中位色':hexof(np.median(reg[m],axis=0)) if m.sum() else None}
json.dump(out,open(r'verify_v2_chip_top.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print(json.dumps(out,ensure_ascii=False,indent=1))
