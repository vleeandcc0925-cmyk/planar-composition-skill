# -*- coding: utf-8 -*-
"""回归基线核对（包内副本）：把一组静帧的 SHA256 与同目录的 基线哈希.txt 逐字节比。

用法：
    python verify_baseline.py <输出目录>

基线文件是 UTF-16LE + CRLF，格式为「<SHA256>  <文件名>」。
退出码：0 = 全部一致；1 = 有不一致或缺失。
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASELINE = os.path.join(HERE, "基线哈希.txt")


def load_baseline():
    for enc in ("utf-16", "utf-8-sig", "utf-8"):
        try:
            with open(BASELINE, encoding=enc) as f:
                txt = f.read()
            if "\x00" in txt:
                continue
            rows = []
            for line in txt.splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = line.split()
                if len(parts) >= 2 and len(parts[0]) == 64:
                    rows.append((parts[0].upper(), " ".join(parts[1:])))
            if rows:
                return rows
        except (UnicodeError, LookupError):
            continue
    raise SystemExit("读不出基线文件：%s" % BASELINE)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if len(sys.argv) != 2:
        print("用法：python verify_baseline.py <输出目录>")
        return 2
    outdir = sys.argv[1]
    base = load_baseline()
    same = 0
    bad = []
    for want, name in base:
        path = os.path.join(outdir, name)
        if not os.path.isfile(path):
            bad.append((name, "缺文件", want, ""))
            continue
        got = sha256(path)
        if got == want:
            same += 1
        else:
            bad.append((name, "不一致", want, got))
    print("基线文件：%s" % BASELINE)
    print("核对目录：%s" % outdir)
    print("结果：%d/%d 一致" % (same, len(base)))
    for name, kind, want, got in bad:
        print("  - %s  %s" % (name, kind))
        print("      基线 %s" % want)
        print("      本次 %s" % (got or "—"))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
