# -*- coding: utf-8 -*-
"""转场：镜头到镜头之间的六种「同位置换主题」转场。

出处：语言层册 7 第 1.6 条（转场家族）与册 9 表 9-C／9-C2（第 32–37 条）。
六种按原文逐条实现：笔刷擦除／白圆扩张／黑圆吞没／斜边擦除／大圆弧扩张／条纹撕裂。

写法约定（和代码库其它模块一样，只用 numpy，不加新依赖）：
1. A、B 是两张**已经出好**的整幅画面（uint8，形状 (高, 宽, 3)）。转场只决定
   「哪一格显示哪一张」，外加边界上的装饰（锯齿、描边、拖影、柔化）。
2. 所有几何参数按 **1920×1080 参考画布的像素**书写——这样和册 9 表 9-C 里的原文数值
   逐字对得上；换画幅时按 画宽/1920、画高/1080 等比缩放，参数不用改。
3. u 是转场进度（0–1），t 是转场开始后的秒数（抖动、滞后淡入这类随时间走的部分用 t）。
4. 每个函数都返回 uint8 画面。u=0 时应当整幅还是 A；u=1 时是否整幅是 B，
   由 scripts/transition.py 在开拍前检查。
"""
import numpy as np
from .core import ease, hex2rgb

REF_W, REF_H = 1920, 1080


def _grid(W, H):
    """把实际画布的每个像素中心换算成参考画布（1920×1080）坐标。"""
    xs = (np.arange(W, dtype=np.float32) + 0.5) * (REF_W / float(W))
    ys = (np.arange(H, dtype=np.float32) + 0.5) * (REF_H / float(H))
    return xs[None, :], ys[:, None]


def _mix(A, B, m):
    """m：形状 (高, 宽) 的 0–1 权重，1 显示新画面 B，0 显示旧画面 A。"""
    m = np.clip(m, 0.0, 1.0).astype(np.float32)[..., None]
    out = A.astype(np.float32) * (1.0 - m) + B.astype(np.float32) * m
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def _paint(img, color, alpha):
    """把 color（#RRGGBB）按 alpha（形状 (高, 宽)）刷到 img 上。"""
    c = np.array(hex2rgb(color), np.float32) * 255.0
    a = np.clip(alpha, 0.0, 1.0).astype(np.float32)[..., None]
    out = img.astype(np.float32) * (1.0 - a) + c * a
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def _tri(z):
    """三角波：周期 1，取值 -1..1（z 为整数时取 -1，半周期处取 +1）。"""
    f = z - np.floor(z + 0.5)
    return 2.0 * np.abs(2.0 * f) - 1.0


def _keyed(keys, t):
    """分段线性：keys = [[秒, 值], ...]，按转场内的秒数 t 取值。"""
    if t <= keys[0][0]:
        return float(keys[0][1])
    for (t0, v0), (t1, v1) in zip(keys[:-1], keys[1:]):
        if t <= t1:
            return float(v0 + (v1 - v0) * (t - t0) / max(t1 - t0, 1e-6))
    return float(keys[-1][1])


# ---------------------------------------------------------------------------
# 第 32 条　笔刷擦除
# 原文：白区从右向左推入，边界是竖向锯齿。
#       边界 x：0.5 秒 1835 → 0.8 秒 1075 → 1.2 秒 975；之后在 970–1005 之间 ±17px 抖动；
#       齿幅 ±15px、齿距约 8px；边界左侧 200–400px 有水平蓝色拖影条纹。
# ---------------------------------------------------------------------------
def brush_wipe(A, B, u, spec, t=0.0, dur=None):
    H, W = A.shape[:2]
    X, Y = _grid(W, H)
    # keys 写的是「转场内的秒数」：原文 0.5→0.8→1.2 秒，转场窗口是 0.5–1.2 秒，
    # 换算成转场内秒数就是 0.0→0.3→0.7。
    keys = spec.get("keys", [[0.0, 1835.0], [0.3, 1075.0], [0.7, 975.0]])
    base = _keyed(keys, t)
    jit = spec.get("jitter")
    if jit and t > keys[-1][0]:
        lo, hi = float(jit.get("lo", 970.0)), float(jit.get("hi", 1005.0))
        amp = float(jit.get("amp", 17.0))
        per = float(jit.get("period", 0.12))
        base = float(np.clip((lo + hi) / 2.0 + amp * np.sin(2 * np.pi * (t - keys[-1][0]) / per), lo, hi))
    tooth_amp = float(spec.get("tooth_amp", 15.0))
    pitch = float(spec.get("tooth_pitch", 8.0))
    # 锯齿按「行号」取样，不按像素中心：齿距 8px 时，8 行一个周期里只有按整数行取样
    # 才采得到三角波的峰和谷（±1），齿幅才真的是 ±15px；按像素中心取样最大只到 ±0.75。
    yrow = (np.arange(H, dtype=np.float32) * (REF_H / float(H)))[:, None]
    bx = base + tooth_amp * _tri(yrow / pitch)         # 形状 (高, 1)：每一行的边界 x
    m = (X >= bx).astype(np.float32)                   # 边界右侧是推入的白区（新画面）
    img = _mix(A, B, m)
    st = spec.get("streak")
    if st:
        rng = np.random.default_rng(int(st.get("seed", 0)))
        band = max(1, int(round(float(st.get("band", 3.0)) * H / REF_H)))
        n = int(np.ceil(H / float(band)))
        L = rng.uniform(float(st.get("len_min", 200.0)), float(st.get("len_max", 400.0)), size=n)
        Lrow = np.repeat(L, band)[:H].astype(np.float32)[:, None]
        x0 = bx - Lrow                                   # 每条拖影的左端
        soft = float(st.get("soft", 20.0))
        a = np.clip((X - x0) / max(soft, 1e-6), 0.0, 1.0) * (X < bx) * float(st.get("alpha", 0.55))
        img = _paint(img, st.get("color", "#2F6BFF"), a)
    return img


# ---------------------------------------------------------------------------
# 第 33 条　白圆扩张
# 原文：以太阳为圆心的白圆扩满全屏；圆心约 (683,490)，半径 120 → 470 → 全屏，
#       约 0.2–0.25 秒，先慢后快（ease-in）。
# ---------------------------------------------------------------------------
def white_circle(A, B, u, spec, t=0.0, dur=None):
    H, W = A.shape[:2]
    X, Y = _grid(W, H)
    cx, cy = spec.get("center", [683.0, 490.0])
    r0 = float(spec.get("r0", 120.0))
    d = np.hypot(X - cx, Y - cy)
    r1 = spec.get("r1")
    if r1 is None:                                       # 「全屏」：圆心到最远角的距离
        r1 = float(max(np.hypot(cx - x, cy - y) for x in (0.0, REF_W) for y in (0.0, REF_H)))
    k = ease(spec.get("ease", "in"), u)
    r = r0 + (float(r1) - r0) * k
    soft = float(spec.get("soft", 1.0))                  # 原文没写柔化：硬边，只留 1px 抗锯齿
    m = np.clip((r - d) / max(soft, 1e-6) + 0.5, 0.0, 1.0)
    return _mix(A, B, m)


# ---------------------------------------------------------------------------
# 第 34 条　黑圆吞没
# 原文：太阳黑圆放大成遮罩；半径 110 → 700，约 0.35 秒，
#       边缘带 200–600px 的放射状模糊条纹。
# ---------------------------------------------------------------------------
def black_circle(A, B, u, spec, t=0.0, dur=None):
    H, W = A.shape[:2]
    X, Y = _grid(W, H)
    cx, cy = spec.get("center", [960.0, 540.0])
    r0, r1 = float(spec.get("r0", 110.0)), float(spec.get("r1", 700.0))
    d = np.hypot(X - cx, Y - cy)
    ang = np.degrees(np.arctan2(Y - cy, X - cx)) % 360.0
    sec = float(spec.get("sector_deg", 3.0))
    n = max(1, int(round(360.0 / sec)))
    rng = np.random.default_rng(int(spec.get("seed", 0)))
    len_min, len_max = float(spec.get("len_min", 200.0)), float(spec.get("len_max", 600.0))
    prof = spec.get("len_profile", "streak")
    if prof == "random":
        # 对照用：每个方向格在 200–600px 里随机取长度
        L = rng.uniform(len_min, len_max, size=n)
    else:
        # 默认：长度随方向平滑变化（水平／竖直方向最长、对角线方向最短），再叠一点抖动做出条纹感。
        # 原文只给了「200–600px」这个区间，没给长度怎么分布；纯随机分布盖不满全屏（见技术页 5.10 节）。
        pw = float(spec.get("len_pow", 0.35))
        jit = float(spec.get("len_jitter", 0.08))
        mid = (np.arange(n, dtype=np.float32) + 0.5) * sec
        f = np.abs(np.cos(np.radians(2.0 * mid))) ** pw
        f = np.clip(f + rng.uniform(-jit, jit, size=n), 0.0, 1.0)
        L = len_min + (len_max - len_min) * f
    idx = np.minimum((ang / sec).astype(np.int32), n - 1)
    k = ease(spec.get("ease", "linear"), u)
    r = r0 + (r1 - r0) * k
    # 条纹带宽度随半径等比放大：原文的 200–600px 是半径 700 时的读数；
    # 起点半径只有 110，若条纹带一上来就是 200–600px，半幅画面会在转场开始前就被吞掉。
    # 想要「从一开始就固定 200–600px」可以把 band_scale 写成 "fixed"。
    if spec.get("band_scale", "radius") != "fixed":
        L = L * (r / max(r1, 1e-6))
    Leff = L[idx].astype(np.float32)                     # 每个方向上的条纹长度
    soft = float(spec.get("soft", 40.0))                 # 条纹末端的柔化宽度
    m = np.clip((r + Leff - d) / max(soft, 1e-6), 0.0, 1.0)
    return _mix(A, B, m)


# ---------------------------------------------------------------------------
# 第 35 条　斜边擦除
# 原文：直线分界，白从右进／黑从左进；倾角约 5.8°，边缘 20px 亮蓝描边 + 6px 细副线，
#       0.2–0.3 秒；新画面内容滞后淡入。
# ---------------------------------------------------------------------------
def slant_wipe(A, B, u, spec, t=0.0, dur=None):
    H, W = A.shape[:2]
    X, Y = _grid(W, H)
    tan = float(np.tan(np.radians(float(spec.get("angle_deg", 5.8)))))
    dirn = spec.get("dir", "right")                      # right＝新画面从右进；left＝从左进
    half = abs(tan) * REF_H / 2.0
    # 起点／终点要再往外让出描边与副线的宽度，否则一开场描边就压在画面里
    pad = half + float(spec.get("stroke_w", 20.0)) / 2.0 + float(spec.get("sub_gap", 6.0)) + float(spec.get("sub_w", 6.0)) + 2.0
    if dirn == "right":
        xs, xe = REF_W + pad, -pad
    else:
        xs, xe = -pad, REF_W + pad
    k = ease(spec.get("ease", "linear"), u)
    x0 = xs + (xe - xs) * k
    s = X - (x0 + (Y - REF_H / 2.0) * tan)              # >0 在分界线右侧（参考像素）
    m = (s > 0) if dirn == "right" else (s < 0)
    lag = float(spec.get("lag", 0.0))
    fade = float(spec.get("fade", 0.0))
    if fade > 0:                                         # 新画面内容滞后淡入
        a = float(np.clip((t - lag) / fade, 0.0, 1.0))
        if a < 1.0:
            fill = spec.get("fill")
            fc = (np.array(hex2rgb(fill), np.float32) * 255.0) if fill else B[0, 0].astype(np.float32)
            B = np.clip(B.astype(np.float32) * a + fc * (1.0 - a) + 0.5, 0, 255).astype(np.uint8)
    img = _mix(A, B, m.astype(np.float32))
    sw = float(spec.get("stroke_w", 20.0))
    gap = float(spec.get("sub_gap", 6.0))
    sub_w = float(spec.get("sub_w", 6.0))
    side = -1.0 if dirn == "right" else 1.0              # 副线画在旧画面那一侧
    a_main = (np.abs(s) <= sw / 2.0).astype(np.float32)
    a_sub = ((s * side >= sw / 2.0 + gap) & (s * side <= sw / 2.0 + gap + sub_w)).astype(np.float32)
    img = _paint(img, spec.get("stroke_color", "#2F6BFF"), a_main)
    img = _paint(img, spec.get("sub_color", spec.get("stroke_color", "#2F6BFF")), a_sub)
    return img


# ---------------------------------------------------------------------------
# 第 36 条　大圆弧扩张
# 原文：圆心在画面右侧外的大圆扩满全屏；半径约 1300px，0.2 秒，硬边 + 约 120px 柔化。
# ---------------------------------------------------------------------------
def big_arc(A, B, u, spec, t=0.0, dur=None):
    H, W = A.shape[:2]
    X, Y = _grid(W, H)
    cx, cy = spec.get("center", [2120.0, 540.0])
    r0, r1 = float(spec.get("r0", 80.0)), float(spec.get("r1", 1300.0))
    soft = float(spec.get("soft", 120.0))
    d = np.hypot(X - cx, Y - cy)
    k = ease(spec.get("ease", "linear"), u)
    r = r0 + (r1 - r0) * k
    m = np.where(d <= r, 1.0, np.clip(1.0 - (d - r) / max(soft, 1e-6), 0.0, 1.0))
    return _mix(A, B, m)


# ---------------------------------------------------------------------------
# 第 37 条　条纹撕裂
# 原文：边界是 100–150px 宽的水平条纹带；每条 1–2px 高，约 3500px/秒，0.6 秒。
# ---------------------------------------------------------------------------
def stripe_tear(A, B, u, spec, t=0.0, dur=None):
    H, W = A.shape[:2]
    X, Y = _grid(W, H)
    speed = float(spec.get("speed", 3500.0))
    dur = float(dur if dur is not None else spec.get("dur", 0.6))
    band = float(spec.get("band", 125.0))
    hmin, hmax = int(spec.get("stripe_min", 1)), int(spec.get("stripe_max", 2))
    dirn = spec.get("dir", "ltr")
    rng = np.random.default_rng(int(spec.get("seed", 0)))
    off = np.zeros(H, np.float32)
    y = 0
    while y < H:                                          # 每条 1–2px 高，各自在带内随机落点
        h = int(rng.integers(hmin, hmax + 1))
        off[y:y + h] = float(rng.random()) * band
        y += h
    lead_end = REF_W + band                              # 收尾时每一行都已切完
    lead = lead_end - speed * (dur - t)
    b = lead - off                                       # 每一行的切换位置（参考像素）
    if dirn == "ltr":
        m = (X < b[:, None]).astype(np.float32)
    else:
        m = (X > (REF_W - b[:, None])).astype(np.float32)
    return _mix(A, B, m)


TRANSITIONS = {
    "brush_wipe": brush_wipe,
    "white_circle": white_circle,
    "black_circle": black_circle,
    "slant_wipe": slant_wipe,
    "big_arc": big_arc,
    "stripe_tear": stripe_tear,
}


def apply(kind, A, B, u, spec=None, t=0.0, dur=None):
    """按名字套用一种转场。"""
    if kind not in TRANSITIONS:
        raise ValueError("未知转场: %s（可用：%s）" % (kind, "、".join(sorted(TRANSITIONS))))
    return TRANSITIONS[kind](A, B, u, spec or {}, t, dur)
