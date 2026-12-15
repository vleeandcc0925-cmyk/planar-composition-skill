# -*- coding: utf-8 -*-
import os, csv, json, glob, numpy as np, statistics as st
from PIL import Image
# 换机器要改这里：ROOT 是 66 张参考图所在的项目根目录，OUT 是图索引的输出目录（其下要有「附件_图索引」子目录）。
# 也可以不改代码，先设环境变量 PC_ROOT=项目根目录、PC_INDEX_OUT=输出目录，再跑本脚本（与 附件\示例\跑全部示例.bat、证据脚本同一套做法）。
# 本机原来的值：ROOT=<素材根>、OUT=<素材根>\视频5拆解与路径_2026-12-14；照抄回去即可。
ROOT = os.environ.get('PC_ROOT', r'<改成你的项目根目录，例如 D:\你的项目根>')
OUT = os.environ.get('PC_INDEX_OUT', r'<改成你的输出目录，例如 <项目根>\视频5拆解与路径_2026-12-14>')
if ROOT.startswith('<') or OUT.startswith('<'):
    raise SystemExit('还没改路径：把 ROOT／OUT 的占位符换成本机真实目录，或先 set PC_ROOT=... 与 set PC_INDEX_OUT=... 再跑。')
paths=sorted(glob.glob(os.path.join(ROOT,"*.jpeg")))+sorted(glob.glob(os.path.join(ROOT,"教程1","*.jpeg")))+sorted(glob.glob(os.path.join(ROOT,"教程2","*.jpeg")))
def hexc(c): return "#%02X%02X%02X"%tuple(int(max(0,min(255,v))) for v in c)
rows=[]
for p in paths:
    im=Image.open(p).convert("RGB"); W,H=im.size
    small=im.resize((min(W,480), max(1,int(min(W,480)*H/W))))
    a=np.asarray(small).astype(np.float32); h,w,_=a.shape
    border=np.concatenate([a[:,:8].reshape(-1,3),a[:,-8:].reshape(-1,3)])
    bg=np.median(border,axis=0); bgL=float(bg.mean())
    r,g,b=a[...,0],a[...,1],a[...,2]; mx=a.max(axis=2); mn=a.min(axis=2)
    yellow=((r>170)&(g>170)&(b<110)).mean(); green=((g>150)&(r<120)&(g-r>70)).mean()
    red=((r>150)&(g<95)&(b<120)).mean(); blue=((b>120)&(b-r>60)&(b-g>40)).mean()
    q=(a//24).astype(np.int32).reshape(-1,3); key=q[:,0]*10000+q[:,1]*100+q[:,2]
    uniq,cnt=np.unique(key,return_counts=True); order=np.argsort(cnt)[::-1]
    gl=a.mean(axis=2)
    edge=float((np.maximum(np.abs(np.diff(gl,axis=1))[:-1,:],np.abs(np.diff(gl,axis=0))[:,:-1])>20).mean())
    sym=float(1.0-np.abs(gl-gl[:,::-1]).mean()/255.0)
    rows.append(dict(file=os.path.basename(p),folder=os.path.relpath(os.path.dirname(p),ROOT),
        w=W,h=H,aspect=round(W/H,3),bg=hexc(bg),bgL=round(bgL,1),
        dark=round(100*float((mx<70).mean()),1),light=round(100*float((mn>200).mean()),1),
        yellow=round(100*float(yellow),2),green=round(100*float(green),2),red=round(100*float(red),2),blue=round(100*float(blue),2),
        sat=round(float((mx-mn).mean()),1),ncol=int(len(uniq)),top1=round(float(cnt[order[0]]/cnt.sum()),3),
        edge=round(edge,3),sym=round(sym,3),accent_total=round(100*float(yellow+green+red+blue),2)))
with open(os.path.join(OUT,"附件_图索引","图索引_实测.csv"),"w",newline="",encoding="utf-8-sig") as f:
    wr=csv.DictWriter(f,fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
json.dump(rows,open(os.path.join(OUT,"附件_图索引","图索引_实测.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print("n=",len(rows))
print("深底(<110) %d / 中(110-190) %d / 浅(>190) %d"%(sum(1 for r in rows if r["bgL"]<110),sum(1 for r in rows if 110<=r["bgL"]<=190),sum(1 for r in rows if r["bgL"]>190)))
print("照片感(edge>0.10) %d 张 ; 平涂(ncol<120) %d 张"%(sum(1 for r in rows if r["edge"]>0.10),sum(1 for r in rows if r["ncol"]<120)))
print("强调色>10%% %d 张 ; 对称度>0.90 %d 张"%(sum(1 for r in rows if r["accent_total"]>10),sum(1 for r in rows if r["sym"]>0.90)))
print("竖版 %d 横版 %d 方 %d"%(sum(1 for r in rows if r["aspect"]<0.9),sum(1 for r in rows if r["aspect"]>1.1),sum(1 for r in rows if 0.9<=r["aspect"]<=1.1)))
print("单色强调(仅一个>3%%):",sum(1 for r in rows if sum(1 for k in ("yellow","green","red","blue") if r[k]>3)==1))
