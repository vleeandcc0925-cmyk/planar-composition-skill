import subprocess, json, numpy as np
FF = r'ffmpeg'
VID = r'13442240269518547.mp4'
W,H = 1440,1080

def frame(n):
    p = subprocess.run([FF,'-v','error','-i',VID,'-vf',f'select=eq(n\\,{n})','-frames:v','1',
                        '-f','rawvideo','-pix_fmt','rgb24','-'], capture_output=True)
    return np.frombuffer(p.stdout, np.uint8).reshape(H,W,3).astype(np.float64)

def hexof(c):
    return '#%02X%02X%02X' % tuple(int(round(v)) for v in c)

out = {}

# ---- 1. 色卡点色：帧 35（002.jpg）四个胶囊标签的色点 ----
f35 = frame(35)
regions = {
 'chip_上_疑似深藏青': (830,45,985,160),
 'chip_左_紫': (195,440,380,530),
 'chip_右_黄绿': (1035,480,1210,545),
 'chip_下_浅白': (555,840,680,1010),
}
chips = {}
for k,(x0,y0,x1,y1) in regions.items():
    reg = f35[y0:y1, x0:x1].reshape(-1,3)
    med = np.median(reg, axis=0)
    d = np.linalg.norm(reg-med, axis=1)
    idx = np.argsort(d)[::-1][:max(30, len(d)//100)]
    top = np.median(reg[idx], axis=0)
    chips[k] = {'区域':[x0,y0,x1,y1], '区域中位色':hexof(med), '最远5%像素中位色':hexof(top),
                '最远像素距离':round(float(d.max()),1)}
out['色卡点色_帧35'] = chips

# ---- 2. 帧 131 左右镜像度（找最佳对称轴）----
def mirror_scores(f):
    g = f.mean(axis=2)
    res = []
    for shift in range(-12, 13):
        if shift >= 0:
            a = g[:, shift:]; b = g[:, :W-shift][:, ::-1]
        else:
            s = -shift
            a = g[:, :W-s]; b = g[:, s:][:, ::-1]
        n = min(a.shape[1], b.shape[1])
        a = a[:, :n].ravel(); b = b[:, :n].ravel()
        r = float(np.corrcoef(a,b)[0,1])
        res.append((shift, round(r,4)))
    return res

for n in (131, 107, 203, 322, 371):
    f = frame(n)
    ms = mirror_scores(f)
    best = max(ms, key=lambda t: t[1])
    g = f.mean(axis=2)
    out[f'左右镜像_帧{n}'] = {'偏移0相关': dict(ms)[0], '最佳偏移': best[0], '最佳相关': best[1],
                              '整幅亮度中位': round(float(np.median(g)),1)}

# ---- 3. 帧 131 竖向结构：紫色竖条与白块的位置/宽度 ----
f131 = frame(131)
row = f131[540]  # 中线
# 找紫色：R,B 高 G 低
purple = (row[:,0] > 60) & (row[:,2] > 120) & (row[:,1] < row[:,2] * 0.7)
xs = np.where(purple)[0]
segs = []
if len(xs):
    s = xs[0]; p = xs[0]
    for x in xs[1:]:
        if x != p+1:
            segs.append([int(s), int(p)]); s = x
        p = x
    segs.append([int(s), int(p)])
out['帧131_中线紫色段'] = segs
white = (row.min(axis=1) > 200)
xs = np.where(white)[0]
segs = []
if len(xs):
    s = xs[0]; p = xs[0]
    for x in xs[1:]:
        if x != p+1:
            segs.append([int(s), int(p)]); s = x
        p = x
    segs.append([int(s), int(p)])
out['帧131_中线白段'] = segs

# ---- 4. #1E1E2F 在各对齐帧的占比（绝对容差 40，仅核验出现）----
tgt = np.array([0x1E,0x1E,0x2F], float)
pres = {}
for n in (11,35,59,83,107,131,155,179,203,227,251,275,299,322,347,371):
    f = frame(n)
    d = np.linalg.norm(f - tgt, axis=2)
    pres[n] = {'占比_容差40': round(float((d <= 40).mean()*100),3),
               '命中像素中位色': hexof(np.median(f[d <= 40], axis=0)) if (d<=40).any() else None}
out['深藏青1E1E2F_出现核验'] = pres

# ---- 5. 黄色 #E1E12F 是否作为大面积色块出现（排除黄绿污染）----
tgt2 = np.array([0xE1,0xE1,0x2F], float)
yel = {}
for n in (11,35,59,83,107,131,155,179,203,227,251,275,299,322,347,371):
    f = frame(n)
    d = np.linalg.norm(f - tgt2, axis=2)
    m = d <= 25
    yel[n] = {'占比_容差25': round(float(m.mean()*100),4),
              '命中中位色': hexof(np.median(f[m], axis=0)) if m.any() else None}
out['黄E1E12F_紧容差核验'] = yel

json.dump(out, open(r'verify_v2_palette_sym.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
