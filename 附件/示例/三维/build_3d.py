# -*- coding: utf-8 -*-
"""三维（B6）小样：把几何体投影成多边形，交给现有算子 op_poly 逐面叠出来。

跑法：python build_3d.py
输出：..\输出\示例19…示例24 六张 PNG ＋ 本目录 _测量_三维.json

版本：v1.0（2026-12-14）
变更记录：
  v1.0  2026-12-14  首版。三件事：① 用「投影成多边形 + op_poly 逐面叠」证明这套语言的几何主体
                    能在位图 Python 上出立体画面；② 自己写一份深度缓冲参考，量画家算法的错；
                    ③ 量视差（近层位移/远层位移）、去光版与正交版的 64×36 遮蔽交并比。
                    只调用包内代码库（附件/技术/代码库/scripts），一个字没改。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.environ.get("PC_SCRIPTS") or os.path.join(HERE, "..", "..", "技术", "代码库", "scripts")
sys.path.insert(0, os.path.abspath(SCRIPTS))

import numpy as np                      # noqa: E402
from PIL import Image, ImageDraw        # noqa: E402

from pc.core import Canvas, hex2rgb     # noqa: E402
from pc.layer import OPS                # noqa: E402
from pc import texture, measure         # noqa: E402

OUT = os.path.abspath(os.path.join(HERE, "..", "输出"))
W, H = 1920, 1080
BG = "#141414"
ACCENT = "#3B4BFF"
F = 3.0             # 焦距（屏幕比例的换算系数）：主方块约占 45% 画高


# ---------------- 几何 ----------------
def rot3(v, yaw_deg, pitch_deg):
    """绕 y 轴偏航、绕 x 轴俯仰（度）。旋转只用来让面朝着镜头和光，不改体块本身。"""
    a = np.radians(yaw_deg)
    b = np.radians(pitch_deg)
    ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    return rx.dot(ry).dot(v)


def box(cx, cy, cz, hx, hy, hz, base, rot=(0.0, 0.0)):
    """一个长方体：6 个面，每面 4 个顶点（世界坐标）＋ 外法线 ＋ 底色。"""
    grid = {}
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                grid[(i, j, k)] = np.array([cx + (2 * i - 1) * hx,
                                            cy + (2 * j - 1) * hy,
                                            cz + (2 * k - 1) * hz], np.float64)
    faces = []
    for axis in (0, 1, 2):
        others = [a for a in (0, 1, 2) if a != axis]
        for side in (0, 1):
            order = []
            for u in (0, 1):
                for v in (0, 1):
                    key = [0, 0, 0]
                    key[axis] = side
                    key[others[0]] = u
                    key[others[1]] = v
                    order.append(tuple(key))
            order = [order[0], order[1], order[3], order[2]]
            n = np.zeros(3)
            n[axis] = 1.0 if side == 1 else -1.0
            if rot != (0.0, 0.0):
                n = rot3(n, *rot)
                quad = [np.array([cx, cy, cz]) + rot3(np.array(g) - np.array([cx, cy, cz]), *rot)
                        for g in [grid[k] for k in order]]
            else:
                quad = [grid[k] for k in order]
            faces.append({"quad": quad, "normal": n, "base": base})
    return faces


def plane(cx, cy, cz, hx, hy, base):
    """一块正对镜头的薄板（后景）。"""
    quad = [np.array([cx - hx, cy - hy, cz]), np.array([cx + hx, cy - hy, cz]),
            np.array([cx + hx, cy + hy, cz]), np.array([cx - hx, cy + hy, cz])]
    return [{"quad": quad, "normal": np.array([0.0, 0.0, -1.0]), "base": base}]


def project(pt, cam):
    """透视投影：世界坐标 -> 屏幕比例坐标。cam = (cx, cy, 平移x)。"""
    x, y, z = pt[0] - cam[0], pt[1] - cam[1], pt[2]
    z = max(z, 0.05)
    sx = F * x / z
    sy = F * y / z
    return (0.5 + sx, 0.5 - sy)


S_ORTH = F / 2.2      # 正交版按「主体所在那个距离」的缩放取，才和透视版可比


def project_ortho(pt, cam):
    """正交投影：没有远近缩放（＝平面化的那一版）。"""
    return (0.5 + S_ORTH * (pt[0] - cam[0]), 0.5 - S_ORTH * (pt[1] - cam[1]))


# ---------------- 着色 ----------------
L_KEY = np.array([-0.45, 0.72, -0.55]);  L_KEY /= np.linalg.norm(L_KEY)
L_ACC = np.array([0.25, 0.95, -0.20]);   L_ACC /= np.linalg.norm(L_ACC)   # 强调色＝从上方打下来的一束光


def shade(face, light=True):
    n = face["normal"]
    base = np.array(hex2rgb(face["base"]), np.float64)
    if not light:
        return base
    lam = max(0.0, float(np.dot(n, L_KEY)))
    c = base * (0.16 + 0.84 * lam)
    k = float(np.dot(n, L_ACC))
    if k > 0.85:                     # 强调色只当「一束光」，只落在最正对的那一面
        t = min(1.0, (k - 0.85) / 0.10)
        c = c * (1 - 0.92 * t) + np.array(hex2rgb(ACCENT), np.float64) * 0.92 * t
    return np.clip(c, 0, 1)


def to_hex(c):
    return "#%02X%02X%02X" % tuple(int(round(v * 255)) for v in c)


def scene_main():
    faces = []
    faces += plane(0.12, 0.06, 4.6, 0.62, 0.40, "#2E2E2E")      # 后景板（远）
    faces += box(0.20, -0.12, 3.30, 0.11, 0.11, 0.11, "#8A8A8A", rot=(-14.0, -10.0))  # 次体（中）
    faces += box(-0.03, 0.02, 2.20, 0.17, 0.17, 0.17, "#C9C9C9", rot=(20.0, -15.0))  # 主体（近）
    return faces


def scene_cross():
    """两个相交的方块：专门用来逼出画家算法的错。"""
    a = box(-0.06, 0.0, 2.4, 0.15, 0.15, 0.15, "#C9C9C9", rot=(18.0, -14.0))
    b = box(0.08, 0.02, 2.4, 0.15, 0.15, 0.15, "#6E6E6E", rot=(-22.0, 8.0))
    return a + b


# ---------------- 画 ----------------
CAM = (0.0, 0.06)     # 镜头略高于主体，才看得到顶面（强调光打的那一面）


def draw(faces, path=None, cam=CAM, light=True, ortho=False, halftone=False, skeleton=True):
    c = Canvas(W, H, BG, seed=3)
    if skeleton:                     # 骨架外露：一层发丝网格（册 1）
        grid = OPS["grid"](W, H, {"x": 0.06, "y": 0.08, "cols": 14, "rows": 8,
                                  "cw": 0.062, "ch": 0.105, "stroke": 0.0004, "color": "#232323"})
        c.blend(grid)
    # 画家算法：按质心 z 从远到近
    order = sorted(faces, key=lambda f: -float(np.mean([p[2] for p in f["quad"]])))
    for f in order:
        prj = project_ortho if ortho else project
        pts = [prj(p, cam) for p in f["quad"]]
        col = to_hex(shade(f, light))
        c.blend(OPS["poly"](W, H, {"points": pts, "color": col, "alpha": 1.0}))
    img = c.to_uint8().astype(np.float32) / 255.0
    if halftone:
        rgba = np.dstack([img, np.ones(img.shape[:2], np.float32)])
        rgba = texture.apply(rgba, {"kind": "halftone", "cell": 10, "angle": 45.0, "amount": 0.35},
                             W, H, seed=11)
        img = rgba[..., :3]
    img8 = (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
    if path:
        Image.fromarray(img8).save(path)
    return img8


# ---------------- 量 ----------------
def id_maps(faces, cam=CAM):
    """画家算法的「每像素是第几面」与深度缓冲参考，逐像素比。"""
    order = sorted(range(len(faces)), key=lambda i: -float(np.mean([p[2] for p in faces[i]["quad"]])))
    # 画家：按远到近画 id
    im_p = Image.new("I", (W, H), -1)
    dp = ImageDraw.Draw(im_p)
    for i in order:
        pts = [(project(p, cam)[0] * W, project(p, cam)[1] * H) for p in faces[i]["quad"]]
        dp.polygon(pts, fill=i + 1)
    painter = np.array(im_p, np.int32)
    painter[painter < 0] = 0

    # 深度缓冲：三角形逐像素插值 z，取最近
    zb = np.full((H, W), 1e9, np.float64)
    idb = np.zeros((H, W), np.int32)
    for i, f in enumerate(faces):
        q = f["quad"]
        for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
            tri2 = [(project(p, cam)[0] * W, project(p, cam)[1] * H, p[2]) for p in tri]
            xs = [t[0] for t in tri2]; ys = [t[1] for t in tri2]
            x0, x1 = max(0, int(min(xs))), min(W - 1, int(max(xs)) + 1)
            y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)) + 1)
            if x1 <= x0 or y1 <= y0:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            (ax, ay, az), (bx, by, bz), (cx2, cy2, cz) = tri2
            den = (by - cy2) * (ax - cx2) + (cx2 - bx) * (ay - cy2)
            if abs(den) < 1e-9:
                continue
            w0 = ((by - cy2) * (gx - cx2) + (cx2 - bx) * (gy - cy2)) / den
            w1 = ((cy2 - ay) * (gx - cx2) + (ax - cx2) * (gy - cy2)) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
            if not inside.any():
                continue
            z = w0 * az + w1 * bz + w2 * cz
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            win = inside & (z < sub)
            sub[win] = z[win]
            ids = idb[y0:y1 + 1, x0:x1 + 1]
            ids[win] = i + 1
    return painter, idb


def mismatch(faces):
    """只在「两边至少一边有面」的像素上比：背景不算错。"""
    painter, zb = id_maps(faces)
    union = (painter > 0) | (zb > 0)
    differ = (painter != zb) & union
    return {"并集像素数": int(union.sum()),
            "不同像素数": int(differ.sum()),
            "占并集%": round(float(differ.sum()) / max(1, int(union.sum())) * 100, 3),
            "画家算法在并集内的覆盖率%": round(float((painter > 0).sum()) / max(1, int(union.sum())) * 100, 2)}


def grid_occ(img8, size=(64, 36), bg=BG, tol=30):
    a = img8.astype(np.int16)
    d = np.abs(a - np.array([int(bg[1:3], 16), int(bg[3:5], 16), int(bg[5:7], 16)], np.int16)).sum(2)
    occ = (d > tol).astype(np.float32)
    sx, sy = W // size[0], H // size[1]
    occ = occ[:size[1] * sy, :size[0] * sx].reshape(size[1], sy, size[0], sx).mean((1, 3))
    return occ > 0.3


def iou(a, b):
    i = np.logical_and(a, b).sum()
    u = np.logical_or(a, b).sum()
    return float(i) / float(u) if u else 0.0


def parallax(faces, dx=0.06, cam=CAM):
    """镜头横移后，各层在屏幕上挪了几像素。"""
    near = [f for f in faces if np.mean([p[2] for p in f["quad"]]) < 2.6]
    far = [f for f in faces if np.mean([p[2] for p in f["quad"]]) > 3.6]
    def shift(fs):
        if not fs:
            return None
        p0 = np.mean([project(p, cam)[0] for f in fs for p in f["quad"]])
        p1 = np.mean([project(p, (cam[0] + dx, cam[1]))[0] for f in fs for p in f["quad"]])
        return round(float(p1 - p0) * W, 2)
    sn, sf = shift(near), shift(far)
    return {"镜头横移_世界单位": dx, "近层位移px": sn, "远层位移px": sf,
            "近远比": round(sn / sf, 2) if sf else None,
            "近层z": round(float(np.mean([p[2] for f in near for p in f["quad"]])), 2),
            "远层z": round(float(np.mean([p[2] for f in far for p in f["quad"]])), 2)}


def main():
    os.makedirs(OUT, exist_ok=True)
    R = {}
    faces = scene_main()

    img_full = draw(faces, os.path.join(OUT, "示例19_三维_体块_1920x1080.png"), light=True, halftone=True)
    img_nolight = draw(faces, os.path.join(OUT, "示例20_三维_去光去材质_1920x1080.png"),
                       light=False, halftone=False, skeleton=False)
    img_ortho = draw(faces, os.path.join(OUT, "示例21_三维_正交版_1920x1080.png"),
                     light=False, ortho=True, halftone=False, skeleton=False)
    # 视差：同一场景，镜头横移 0.06 世界单位
    draw(faces, os.path.join(OUT, "示例23_三维_镜头横移_1920x1080.png"),
         cam=(CAM[0] + 0.06, CAM[1]), light=True, halftone=True)

    cross = scene_cross()
    draw(cross, os.path.join(OUT, "示例22_三维_相交体块_画家算法_1920x1080.png"), light=True)
    R["画家算法_vs_深度缓冲_主场景"] = mismatch(faces)
    R["画家算法_vs_深度缓冲_相交场景"] = mismatch(cross)
    R["视差"] = parallax(faces)

    blocks = [f for f in faces if f["base"] != "#2E2E2E"]      # 后景板不算「体块关系」
    img_nolight = draw(blocks, None, light=False, halftone=False, skeleton=False)
    img_ortho = draw(blocks, None, light=False, ortho=True, halftone=False, skeleton=False)
    a = grid_occ(img_nolight)
    b = grid_occ(img_ortho)
    R["去光版_vs_正交版_64x36"] = {"交并比": round(iou(a, b), 3),
                                  "去光版占用格": int(a.sum()), "正交版占用格": int(b.sum()),
                                  "共同占用格": int(np.logical_and(a, b).sum())}

    # 强调色与颜色数（走语言层同一把尺子，0–255）
    small = measure.shrink(img_full)
    acc = measure.accent_measure(small, np.asarray(measure.hex2rgb(ACCENT), np.float64),
                                 np.asarray(measure.hex2rgb(BG), np.float64))
    hb = measure.hue_bins(small)
    nb, sat = hb[0], hb[1]
    R["强调色"] = {"读数%": round(float(acc["share_rgb"]), 3),
                  "丁R复核%": round(float(acc["share_lab"]), 3),
                  "尺子": measure.triple_line(acc)}
    R["色相桶"] = int(nb)
    R["高饱和像素占比%"] = round(float(sat), 2)
    R["面数"] = len(faces)
    R["底色对主体最亮面ΔE76"] = round(float(measure.de76(
        np.asarray(measure.hex2rgb(BG), np.float64), np.asarray(measure.hex2rgb("#C9C9C9"), np.float64))), 2)
    R["尺寸"] = [W, H]
    # 主体在画幅里占多少（投影后包围盒）
    main_faces = [f for f in faces if abs(np.mean([p[2] for p in f["quad"]]) - 2.2) < 0.05]
    xs = [project(p, CAM)[0] for f in main_faces for p in f["quad"]]
    ys = [project(p, CAM)[1] for f in main_faces for p in f["quad"]]
    R["主体包围盒占画幅"] = {"宽%": round((max(xs) - min(xs)) * 100, 1),
                            "高%": round((max(ys) - min(ys)) * 100, 1)}

    with open(os.path.join(HERE, "_测量_三维.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=2)
    print(json.dumps(R, ensure_ascii=False, indent=2))
    print("已写入 _测量_三维.json")


if __name__ == "__main__":
    main()
