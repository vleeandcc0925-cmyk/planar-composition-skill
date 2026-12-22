import subprocess, json, numpy as np
FF = r'ffmpeg'
VID = r'13442240269518547.mp4'
W,H=1440,1080
p = subprocess.run([FF,'-v','error','-i',VID,'-vf',r'select=eq(n\,35)','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'], capture_output=True)
f = np.frombuffer(p.stdout,np.uint8).reshape(H,W,3).astype(np.float64)

def hexof(c): return '#%02X%02X%02X'%tuple(int(round(v)) for v in c)

out={}
# 上方胶囊内找深藏青色点：在胶囊区域里找 距 #1E1E2F<=30 的像素
tgt=np.array([0x1E,0x1E,0x2F],float)
x0,y0,x1,y1 = 820,40,1000,170
reg = f[y0:y1,x0:x1]
d = np.linalg.norm(reg-tgt,axis=2)
m = d<=30
ys,xs = np.where(m)
out['上胶囊_深藏青像素数'] = int(m.sum())
if m.sum():
    out['上胶囊_深藏青包围盒'] = [int(xs.min())+x0,int(ys.min())+y0,int(xs.max())+x0,int(ys.max())+y0]
    out['上胶囊_深藏青中位色'] = hexof(np.median(reg[m],axis=0))
    # 连通块（4 邻域）计数与最大块尺寸
    lab = np.zeros(m.shape,int); cur=0; sizes=[]
    for j in range(m.shape[0]):
        for i in range(m.shape[1]):
            if m[j,i] and lab[j,i]==0:
                cur+=1; st=[(j,i)]; lab[j,i]=cur; n=0
                while st:
                    a,b=st.pop(); n+=1
                    for da,db in ((1,0),(-1,0),(0,1),(0,-1)):
                        aa,bb=a+da,b+db
                        if 0<=aa<m.shape[0] and 0<=bb<m.shape[1] and m[aa,bb] and lab[aa,bb]==0:
                            lab[aa,bb]=cur; st.append((aa,bb))
                sizes.append(n)
    sizes.sort(reverse=True)
    out['上胶囊_深藏青连通块数'] = len(sizes)
    out['上胶囊_前5块像素数'] = sizes[:5]

# 同样在右胶囊找黄绿点、左胶囊找紫色点、下胶囊找浅白点，核对四色是否各自成点
for name,(X0,Y0,X1,Y1),t in [('右胶囊_黄绿',(1030,470,1215,550),[0xC6,0xFF,0x34]),
                             ('左胶囊_紫',(190,435,385,535),[0x8A,0x2B,0xE2]),
                             ('下胶囊_浅白',(550,835,685,1015),[0xF4,0xF6,0xFC])]:
    r2 = f[Y0:Y1,X0:X1]; dd = np.linalg.norm(r2-np.array(t,float),axis=2); mm = dd<=30
    o = {'像素数': int(mm.sum())}
    if mm.sum():
        yy,xx=np.where(mm)
        o['包围盒']=[int(xx.min())+X0,int(yy.min())+Y0,int(xx.max())+X0,int(yy.max())+Y0]
        o['中位色']=hexof(np.median(r2[mm],axis=0))
    out[name]=o

json.dump(out, open(r'verify_v2_chips.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(out,ensure_ascii=False,indent=1))
