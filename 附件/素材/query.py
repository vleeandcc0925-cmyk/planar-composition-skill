# -*- coding: utf-8 -*-
"""按决策变量查 66 张图。用法：
  python query.py --bg dark --photo yes --accent-max 5
  python query.py --bg light --photo no --orient portrait
字段全部来自图索引_实测.csv（机器算的 12 列），不需要人标也能查。
"""
import csv, argparse, os, sys
HERE=os.path.dirname(os.path.abspath(__file__))
CSV=os.path.join(HERE,"图索引_实测.csv")
def load():
    with open(CSV,encoding="utf-8-sig") as f: return list(csv.DictReader(f))
def num(r,k): return float(r[k])
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--bg",choices=["dark","mid","light"])
    ap.add_argument("--photo",choices=["yes","no"])
    ap.add_argument("--orient",choices=["portrait","landscape","square"])
    ap.add_argument("--accent-max",type=float)
    ap.add_argument("--accent-min",type=float)
    ap.add_argument("--sym-min",type=float)
    ap.add_argument("--limit",type=int,default=12)
    a=ap.parse_args()
    rows=load(); hit=[]
    for r in rows:
        L=num(r,"bgL"); e=num(r,"edge"); asp=num(r,"aspect"); ac=num(r,"accent_total"); s=num(r,"sym")
        if a.bg=="dark" and not L<110: continue
        if a.bg=="mid" and not (110<=L<=190): continue
        if a.bg=="light" and not L>190: continue
        if a.photo=="yes" and not e>0.10: continue
        if a.photo=="no" and not e<=0.10: continue
        if a.orient=="portrait" and not asp<0.9: continue
        if a.orient=="landscape" and not asp>1.1: continue
        if a.orient=="square" and not (0.9<=asp<=1.1): continue
        if a.accent_max is not None and ac>a.accent_max: continue
        if a.accent_min is not None and ac<a.accent_min: continue
        if a.sym_min is not None and s<a.sym_min: continue
        hit.append(r)
    print("命中 %d / %d"%(len(hit),len(rows)))
    print("| 文件 | 画幅 | 底色 | bgL | 强调色合计% | 边缘密度 | 对称度 |")
    print("|---|---|---|---|---|---|---|")
    for r in hit[:a.limit]:
        print("| %s | %s×%s | %s | %s | %s | %s | %s |"%(r["file"][-12:],r["w"],r["h"],r["bg"],r["bgL"],r["accent_total"],r["edge"],r["sym"]))
if __name__=="__main__": main()
