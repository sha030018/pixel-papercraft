#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LittleSkin 皮肤下载器（零第三方依赖，仅使用官方公开只读接口）

接口来源：LittleSkin 用户手册 → 传统加载 API
  https://littleskin.cn/skin/{playername}.png
  https://littleskin.cn/cape/{playername}.png

只访问上述公开接口，不做登录、不绕过鉴权、不批量枚举用户；默认 0.3s 限速。

用法示例：
  python littleskin_scraper.py Steve Notch
  python littleskin_scraper.py --file names.txt --out skins --cape --json
  python littleskin_scraper.py Steve --base64     # 额外导出 data URI，便于贴进纸模生成器
  python littleskin_scraper.py Steve --base https://littleskin.cn  # 换其他 Blessing Skin 站
"""

import argparse
import base64
import json
import os
import re
import struct
import sys
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

DEFAULT_BASE = "https://littleskin.cn"
UA = "PixelPapercraft-SkinFetcher/1.0 (+offline papercraft generator)"
NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")


def safe_name(name):
    """Minecraft 角色名只允许字母数字下划线，顺带防止路径穿越。"""
    n = name.strip()
    if not NAME_RE.match(n):
        raise ValueError("非法角色名（须为 1-16 位字母/数字/下划线）: %r" % name)
    return n


def fetch(url, timeout=15, retries=2):
    """带重试的 GET，返回 bytes；404 直接抛 FileNotFoundError。"""
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/png"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise FileNotFoundError("404 未找到: %s" % url)
            last = e
        except Exception as e:
            last = e
        if attempt < retries:
            time.sleep(0.6 * (attempt + 1))
    raise RuntimeError("请求失败 %s: %s" % (url, last))


def png_info(data):
    """校验 PNG 并返回 (width, height, color_type, bit_depth)。"""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("返回的不是 PNG 图片（可能是错误页面）")
    if data[12:16] != b"IHDR":
        raise ValueError("PNG 缺少 IHDR 块")
    w, h, bd, ct = struct.unpack(">IIBB", data[16:26])
    if w <= 0 or h <= 0:
        raise ValueError("PNG 尺寸异常")
    return w, h, ct, bd


def decode_rgba(data):
    """解码 8-bit PNG 为 RGBA bytes；仅用于启发式判断 Slim 手臂。"""
    w, h, ct, bd = png_info(data)
    if bd != 8 or ct not in (2, 6):
        return None
    chans = {2: 3, 6: 4}[ct]
    pos, idat = 8, []
    while pos + 8 <= len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        if typ == b"IDAT":
            idat.append(data[pos + 8:pos + 8 + ln])
        elif typ == b"IEND":
            break
        pos += 12 + ln
    raw = zlib.decompress(b"".join(idat))
    stride = w * chans
    out = bytearray(w * h * 4)
    prev = bytearray(stride)
    p = 0
    def paeth(a, b, c):
        p = a + b - c
        pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
        return a if pa <= pb and pa <= pc else (b if pb <= pc else c)
    for y in range(h):
        ft = raw[p]; p += 1
        line = bytearray(raw[p:p + stride]); p += stride
        for x in range(stride):
            a = line[x - chans] if x >= chans else 0
            b = prev[x]
            c = prev[x - chans] if x >= chans else 0
            if ft == 1: line[x] = (line[x] + a) & 255
            elif ft == 2: line[x] = (line[x] + b) & 255
            elif ft == 3: line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif ft == 4: line[x] = (line[x] + paeth(a, b, c)) & 255
        for x in range(w):
            s = x * chans
            d = (y * w + x) * 4
            out[d] = line[s]
            out[d + 1] = line[s + 1]
            out[d + 2] = line[s + 2]
            out[d + 3] = line[s + 3] if ct == 6 else 255
        prev = line
    return w, h, bytes(out)


NAME_MODEL_BUILTIN = {
    "alex": "Slim", "mhf_alex": "Slim",
    "steve": "Wide", "mhf_steve": "Wide", "notch": "Wide", "jeb_": "Wide",
    "dinnerbone": "Wide", "grumm": "Wide", "herobrine": "Wide",
    "technoblade": "Wide", "dream": "Wide", "sapnap": "Wide", "georgenotfound": "Wide",
}


def load_model_map(path):
    """读取角色名 → 模型映射 JSON，如 {"MySkin": "Slim"}。"""
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            return {}
        return {str(k).lower(): ("Slim" if str(v).lower() in ("slim", "alex", "true")
                                 else "Wide") for k, v in d.items()}
    except Exception:
        return {}


def model_for_name(name, model_map=None):
    """按角色名匹配模型：自定义映射 > 内置角色名表 > 默认 Wide。"""
    k = name.lower()
    m = model_map or {}
    if k in m:
        return m[k], "自定义映射"
    if k in NAME_MODEL_BUILTIN:
        return NAME_MODEL_BUILTIN[k], "内置角色名"
    return "Wide", "默认"


def download(kind, name, base, out_dir, timeout, retries, emit_b64, model_map=None):
    url = "%s/%s/%s.png" % (base.rstrip("/"), kind, name)
    raw = fetch(url, timeout, retries)
    w, h, _, _ = png_info(raw)
    path = out_dir / ("%s_%s.png" % (name, kind))
    path.write_bytes(raw)
    rec = {"name": name, "kind": kind, "url": url, "file": str(path),
           "width": w, "height": h, "bytes": len(raw)}
    if kind == "skin":
        model, via = model_for_name(name, model_map)
        rec["model"] = model
        rec["model_via"] = via
        rec["slim"] = (model == "Slim")
        if emit_b64:
            b64 = base64.b64encode(raw).decode("ascii")
            (out_dir / ("%s_skin.b64.txt" % name)).write_text(
                "data:image/png;base64," + b64, encoding="ascii")
            rec["data_uri"] = "data:image/png;base64," + b64
    return rec


def main():
    ap = argparse.ArgumentParser(description="LittleSkin 公开皮肤 API 下载器")
    ap.add_argument("names", nargs="*", help="角色名列表（空格分隔）")
    ap.add_argument("-f", "--file", help="从文本文件读取角色名（每行一个）")
    ap.add_argument("-o", "--out", default="skins", help="输出目录（默认 skins）")
    ap.add_argument("--cape", action="store_true", help="同时下载披风")
    ap.add_argument("--base64", action="store_true", help="额外导出 data URI 文本文件")
    ap.add_argument("--json", action="store_true", help="写出 manifest.json 清单")
    ap.add_argument("--base", default=DEFAULT_BASE, help="Blessing Skin 站点根地址")
    ap.add_argument("--delay", type=float, default=0.3, help="请求间隔秒数（默认 0.3）")
    ap.add_argument("--timeout", type=float, default=15, help="单次超时秒数")
    ap.add_argument("--retries", type=int, default=2, help="失败重试次数")
    ap.add_argument("--model-map", help="角色名→模型映射 JSON 文件（如 {\"MySkin\": \"Slim\"}）")
    args = ap.parse_args()

    names = list(args.names)
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            names += [line.strip() for line in f if line.strip() and not line.startswith("#")]
    if not names:
        ap.print_help()
        return 1

    seen, unique = set(), []
    for n in names:
        try:
            n = safe_name(n)
        except ValueError as e:
            print("[跳过]", e, file=sys.stderr)
            continue
        if n not in seen:
            seen.add(n)
            unique.append(n)
    if not unique:
        print("没有有效角色名", file=sys.stderr)
        return 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    model_map = load_model_map(args.model_map)
    records, failed = [], []
    kinds = ["skin", "cape"] if args.cape else ["skin"]

    for i, name in enumerate(unique):
        for kind in kinds:
            try:
                rec = download(kind, name, args.base, out_dir,
                               args.timeout, args.retries, args.base64, model_map)
                records.append(rec)
                extra = (" " + rec["model"] + "(" + rec["model_via"] + ")") if kind == "skin" else ""
                print("[OK] %-16s %-4s %dx%d %dB%s" %
                      (name, kind, rec["width"], rec["height"], rec["bytes"], extra))
            except FileNotFoundError as e:
                failed.append({"name": name, "kind": kind, "error": str(e)})
                print("[MISS] %-15s %-4s 未找到" % (name, kind), file=sys.stderr)
            except Exception as e:
                failed.append({"name": name, "kind": kind, "error": str(e)})
                print("[ERR] %-15s %-4s %s" % (name, kind, e), file=sys.stderr)
            if args.delay > 0:
                time.sleep(args.delay)
        if i < len(unique) - 1 and not args.cape and args.delay > 0:
            pass  # 已在每个请求后限速

    if args.json:
        (out_dir / "manifest.json").write_text(
            json.dumps({"source": args.base, "ok": records, "failed": failed},
                       ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n完成：成功 %d，失败 %d，输出目录 %s" % (len(records), len(failed), out_dir.resolve()))
    return 0 if records else 1


if __name__ == "__main__":
    sys.exit(main())
