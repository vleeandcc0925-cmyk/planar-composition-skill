# -*- coding: utf-8 -*-
# 第三轮测量（2026-12-14）：三处对不上的数字，各按多把尺同时算，不挑一个。
# 用法： python measure5.py [RUNNING 原片路径]（不给参数也能跑，只是少一段参照）
# 输出：measure_report5.json（写在脚本旁边）
#
# ffmpeg 怎么来（v1.0.1，2026-12-14 小修）：脚本自己找，不写死任何一台机器的路径。
#   查找顺序：① 环境变量 PC_FFMPEG（可选，指到具体的 ffmpeg.exe）→ ② PATH 上的 ffmpeg
#   → ③ 几个常见安装位置（winget／chocolatey／scoop／/usr/bin 等）。
#   每个候选都真跑一次 `ffmpeg -version` 验过才算数（PATH 上可能只是 Git Bash 的 sh 垫片，
#   那种文件 Windows 起不来，会被跳过）。全都验不过就打印「未找到 ffmpeg」并以退出码 2 结束，
#   不猜、不静默跳过。
import os, sys, json, glob, shutil, subprocess
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))


def find_ffmpeg():
    cands = []
    env = os.environ.get('PC_FFMPEG')
    if env:
        cands.append(env)
    for name in ('ffmpeg', 'ffmpeg.exe'):
        w = shutil.which(name)
        if w:
            cands.append(w)
    # 常见安装位置：只按目录模式找，不写死用户名与盘符
    pats = [
        os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet', 'Packages', '*', 'ffmpeg*', 'bin', 'ffmpeg.exe'),
        os.path.join(os.environ.get('ProgramFiles', ''), 'ffmpeg', 'bin', 'ffmpeg.exe'),
        os.path.join(os.environ.get('ProgramData', ''), 'chocolatey', 'bin', 'ffmpeg.exe'),
        os.path.join(os.environ.get('USERPROFILE', ''), 'scoop', 'shims', 'ffmpeg.exe'),
        '/usr/bin/ffmpeg', '/usr/local/bin/ffmpeg', '/opt/homebrew/bin/ffmpeg',
    ]
    for pat in pats:
        if not pat or pat.startswith(os.sep):
            cands.append(pat)
        else:
            cands.extend(sorted(glob.glob(pat)))
    seen = set()
    for c in cands:
        if not c or c in seen or not os.path.isfile(c):
            continue
        seen.add(c)
        try:
            r = subprocess.run([c, '-version'], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            continue  # 垫片／权限不足／超时：这个候选不算
        if r.returncode == 0 and 'ffmpeg version' in (r.stdout or ''):
            return c
    return None


FF = find_ffmpeg()
if not FF:
    sys.stderr.write('未找到 ffmpeg：PC_FFMPEG 未设置或无效，PATH 上没有可执行的 ffmpeg，'
                     '常见安装位置（winget／chocolatey／scoop／/usr/bin）也没有。\n'
                     '装好 ffmpeg 后重跑，或把 PC_FFMPEG 指到 ffmpeg.exe 再跑。\n')
    sys.exit(2)

def srgb_to_lin(c):
    c = np.asarray(c, dtype=float) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

def rgb_of(hexstr):
    h = hexstr.lstrip('#')
    return (int(h[0:2],16), int(h[2:4],16), int(h[4:6],16))

def gray8(hexstr):
    r,g,b = rgb_of(hexstr)
    return 0.2126*r + 0.7152*g + 0.0722*b

def rel_lum(hexstr):
    rl = srgb_to_lin(rgb_of(hexstr))
    return float(0.2126*rl[0] + 0.7152*rl[1] + 0.0722*rl[2])

def lstar(hexstr):
    y = max(rel_lum(hexstr), 1e-9)
    return 116.0*(y**(1/3.0)) - 16.0 if y > 0.008856 else 903.3*y

def contrast(a, b):
    la, lb = rel_lum(a), rel_lum(b)
    hi, lo = max(la,lb), min(la,lb)
    return (hi+0.05)/(lo+0.05)

def pair(name, bg, fg, note):
    gb, gf = gray8(bg), gray8(fg)
    return {'case': name, 'note': note, 'bg': bg, 'fg': fg,
            'bg_gray8': round(gb,2), 'fg_gray8': round(gf,2), 'delta_gray8': round(gf-gb,2),
            'ruler_A_share_of_fullscale_pct': round((gf-gb)/255.0*100,2),
            'ruler_B_relative_to_bg_pct': round((gf-gb)/gb*100,2),
            'bg_Lstar': round(lstar(bg),2), 'fg_Lstar': round(lstar(fg),2),
            'ruler_C_delta_Lstar': round(lstar(fg)-lstar(bg),2),
            'ruler_D_contrast_ratio': round(contrast(bg,fg),2)}

def geometry_print():
    p = os.path.abspath(os.path.join(HERE, '..', '..', '示例', '配方11_印刷_A5_300dpi.json'))
    with open(p, 'r', encoding='utf-8') as f:
        r = json.load(f)
    W, H = r['canvas']['w'], r['canvas']['h']
    dpi = 300.0
    lines = [l['params'] for l in r['layers'] if l.get('op') == 'line']
    hs = [q for q in lines if abs(q['y0']-q['y1']) < 1e-9]
    vs = [q for q in lines if abs(q['x0']-q['x1']) < 1e-9]
    h = hs[0]; v = vs[0]
    x0, x1 = sorted((h['x0']*W, h['x1']*W))
    y0, y1 = sorted((v['y0']*H, v['y1']*H))
    trim_x = v['x0']*W
    trim_y = h['y0']*H
    total = x1-x0
    out_px = trim_x-x0
    in_px = x1-trim_x
    return {'file': '附件/示例/配方11_印刷_A5_300dpi.json',
            'canvas_px':[W,H], 'dpi':dpi,
            'bleed_px_from_border_to_trim': round(trim_x,1),
            'bleed_mm': round(trim_x/dpi*25.4,2),
            'h_mark_span_px':[round(x0,1),round(x1,1)], 'h_mark_len_px': round(total,1),
            'v_mark_span_px':[round(y0,1),round(y1,1)], 'v_mark_len_px': round(y1-y0,1),
            'trim_line_x_px': round(trim_x,1), 'trim_line_y_px': round(trim_y,1),
            'overhang_outside_trim_px': round(out_px,1),
            'kept_inside_trim_px': round(in_px,1),
            'overhang_mm': round(out_px/dpi*25.4,3),
            'pct_of_mark_cut': round(out_px/total*100,2),
            'overhang_within_bleed': bool(out_px <= trim_x)}

def accent_from_png():
    p = os.path.abspath(os.path.join(HERE, '..', '..', '示例', '输出', '示例15_品牌_横幅_1400x400.png'))
    a = np.asarray(Image.open(p).convert('RGB')).astype(np.int16)
    flat = a.reshape(-1,3)
    q = (flat // 8 * 8)
    keys, counts = np.unique(q, axis=0, return_counts=True)
    order = np.argsort(-counts)[:8]
    tops = [{'rgb': '#%02X%02X%02X' % tuple(int(c) for c in keys[i]),
             'share_pct': round(float(counts[i])/len(flat)*100,2)} for i in order]
    blue = flat[(abs(flat[:,2]-255)<40) & (flat[:,2]-flat[:,0]>120)]
    accent = '#%02X%02X%02X' % tuple(int(x) for x in np.median(blue, axis=0)) if len(blue) else None
    wt = flat[(flat.min(axis=1) > 240)]
    white = '#%02X%02X%02X' % tuple(int(x) for x in np.median(wt, axis=0)) if len(wt) else None
    return {'file': '附件/示例/输出/示例15_品牌_横幅_1400x400.png',
            'top_quantized_colors': tops,
            'accent_median_hex': accent, 'white_median_hex': white,
            'contrast_white_on_accent_measured': None if not (accent and white) else round(contrast(accent, white),2)}

def running_frame(src):
    out = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..', '复盘查漏_2026-12-14', '_third_tmp'))
    os.makedirs(out, exist_ok=True)
    fp = os.path.join(out, 'running_t7_0.png')
    subprocess.run([FF,'-v','error','-ss','7.0','-i',src,'-frames:v','1','-y',fp], check=True)
    g = np.asarray(Image.open(fp).convert('RGB')).astype(np.float32).mean(axis=2)
    hist = np.bincount(np.clip(g,0,255).astype(np.uint8).ravel(), minlength=256)
    lv = [{'gray8': int(i), 'share_pct': round(float(hist[i])/g.size*100,2)} for i in range(0,41)]
    return {'frame':'RUNNING 7.0s','mean_gray': round(float(g.mean()),2),
            'levels_0_40': [x for x in lv if x['share_pct'] >= 0.05]}

rep = {}
rep['C-2-01_pairs'] = [
  pair('印刷样张 藏字#303030 压底#141414', '#141414', '#303030', '形式-印刷.md:22 自称差 13.55、落在 12–15 里'),
  pair('反例10 藏字#4E4E52 压底#3A3A3E', '#3A3A3E', '#4E4E52', '示例/反例/清单.md:53 自称差 33.7%'),
  pair('RUNNING镜12 参照 底#070707 字#1B1B1B', '#070707', '#1B1B1B', '原文「只比底色亮约 8%」的一种可能取值'),
]
rep['C-2-02_contrast'] = [
  {'case':'示例4 网页 主色#F2F2F2 对底#141414','contrast': round(contrast('#F2F2F2','#141414'),2),'说明.md 写的':16.46},
  {'case':'示例4 网页 次色#C9C9C9 对底#141414','contrast': round(contrast('#C9C9C9','#141414'),2),'说明.md 写的':11.13},
  {'case':'示例4 网页 小字#8A8A8A 对底#141414','contrast': round(contrast('#8A8A8A','#141414'),2),'说明.md 写的':5.34},
  {'case':'示例4 网页 强调色#3B4BFF 对底#141414','contrast': round(contrast('#3B4BFF','#141414'),2),'说明.md 写的':3.19},
  {'case':'白字#FFFFFF 压强调色#3B4BFF','contrast': round(contrast('#FFFFFF','#3B4BFF'),2),'说明.md 写的':5.77},
]
rep['C-2-02_png'] = accent_from_png()
rep['C-2-12_geometry'] = geometry_print()
if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
    rep['RUNNING_frame'] = running_frame(sys.argv[1])
print(json.dumps(rep, ensure_ascii=False, indent=1))
with open(os.path.join(HERE,'measure_report5.json'),'w',encoding='utf-8') as f:
    json.dump(rep, f, ensure_ascii=False, indent=1)
