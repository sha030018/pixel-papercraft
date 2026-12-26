#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LittleSkin 皮肤下载器（零第三方依赖，仅使用官方公开只读接口）

接口来源：LittleSkin 用户手册 → 传统加载 API
  https://littleskin.cn/skin/{playername}.png
  https://littleskin.cn/cape/{playername}.png

只访问上述公开接口，不做登录、不绕过鉴权、不批量枚举用户；默认 0.3s 限速。
Slim / Wide 模型按角色名匹配（像素启发式已移除），与生成器使用同一份内置名单。

用法示例：
  python littleskin_scraper.py Steve Notch
  python littleskin_scraper.py --file names.txt --out skins --cape --json
  python littleskin_scraper.py Steve --base64     # 额外导出 data URI，便于贴进纸模生成器
  python littleskin_scraper.py Steve --base https://littleskin.cn  # 换其他 Blessing Skin 站
  python littleskin_scraper.py MySkin --model-map models.json       # models.json: {"MySkin": "Slim"}
"""

import argparse
import base64
import json
import re
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_BASE = "https://littleskin.cn"
UA = "PixelPapercraft-SkinFetcher/1.1 (+offline papercraft generator)"
NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")
MAX_BYTES = 4 * 1024 * 1024  # 单张皮肤/披风最大 4 MB，防止异常响应占满内存

# 与 pixel-papercraft.html 的 NAME_MODEL_BUILTIN 保持一致
NAME_MODEL_BUILTIN = {
    "alex": "Slim", "mhf_alex": "Slim",
    "steve": "Wide", "mhf_steve": "Wide", "notch": "Wide", "jeb_": "Wide",
    "dinnerbone": "Wide", "grumm": "Wide", "herobrine": "Wide",
    "technoblade": "Wide", "dream": "Wide", "sapnap": "Wide", "georgenotfound": "Wide",
}


def safe_name(name):
    """Minecraft 角色名只允许字母数字下划线，顺带防止路径穿越。"""
    n = name.strip()
    if not NAME_RE.match(n):
        raise ValueError("非法角色名（须为 1-16 位字母/数字/下划线）: %r" % name)
    return n


def safe_base(url):
    """校验站点根地址，避免把请求发到非 HTTP(S) 目标。"""
    u = url.strip().rstrip("/")
    p = urllib.parse.urlparse(u)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ValueError("站点地址须为 http(s):// 开头的完整 URL: %r" % url)
    return u


def fetch(url, timeout=15, retries=2):
    """带重试与大小上限的 GET，返回 bytes；404 直接抛 FileNotFoundError。"""
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/png"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                chunks, total = [], 0
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_BYTES:
                        raise ValueError("响应超过 %d MB，已中止" % (MAX_BYTES // (1024 * 1024)))
                    chunks.append(chunk)
                return b"".join(chunks)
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
    """校验 PNG 魔数、IHDR 与 IEND，返回 (width, height, color_type, bit_depth)。"""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("返回的不是 PNG 图片（可能是错误页面）")
    if len(data) < 33 or data[12:16] != b"IHDR":
        raise ValueError("PNG 缺少 IHDR 块")
    w, h, bd, ct = struct.unpack(">IIBB", data[16:26])
    if w <= 0 or h <= 0 or w > 4096 or h > 4096:
        raise ValueError("PNG 尺寸异常: %dx%d" % (w, h))
    if b"IEND" not in data[-20:]:
        raise ValueError("PNG 数据不完整（缺少 IEND）")
    return w, h, ct, bd


def load_model_map(path):
    """读取角色名 → 模型映射 JSON，如 {"MySkin": "Slim"}。"""
    if not path or not Path(path).is_file():
        return {}
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            return {}
        return {str(k).lower(): ("Slim" if str(v).lower() in ("slim", "alex", "true")
                                 else "Wide") for k, v in d.items()}
    except Exception as e:
        print("[警告] 读取模型映射失败 %s: %s" % (path, e), file=sys.stderr)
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


def download(kind, name, base, out_dir, timeout, retries, emit_b64, model_map=None, forced_model=None):
    url = "%s/%s/%s.png" % (base, kind, name)
    raw = fetch(url, timeout, retries)
    w, h, _, _ = png_info(raw)
    path = out_dir / ("%s_%s.png" % (name, kind))
    path.write_bytes(raw)
    rec = {"name": name, "kind": kind, "url": url, "file": str(path),
           "width": w, "height": h, "bytes": len(raw)}
    if kind == "skin":
        if forced_model:
            model, via = forced_model, "命令行指定"
        else:
            model, via = model_for_name(name, model_map)
        rec["model"] = model
        rec["model_via"] = via
        rec["slim"] = (model == "Slim")
        if emit_b64:
            data_uri = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
            (out_dir / ("%s_skin.b64.txt" % name)).write_text(data_uri, encoding="ascii")
            rec["data_uri"] = data_uri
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
    ap.add_argument("--model-map", help="角色名→模型映射 JSON 文件（默认自动读取当前目录 models.json）")
    ap.add_argument("--model", choices=["Slim", "Wide"], help="强制指定所有皮肤的模型（覆盖角色名匹配）")
    args = ap.parse_args()

    names = list(args.names)
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            names += [line.strip() for line in f if line.strip() and not line.startswith("#")]
    if not names:
        ap.print_help()
        return 1

    try:
        base = safe_base(args.base)
    except ValueError as e:
        print(e, file=sys.stderr)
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
    map_path = args.model_map or (Path("models.json") if Path("models.json").is_file() else None)
    model_map = load_model_map(map_path)
    if map_path and model_map:
        print("[模型映射] 使用 %s（%d 条）" % (map_path, len(model_map)))
    records, failed = [], []
    kinds = ["skin", "cape"] if args.cape else ["skin"]

    for name in unique:
        for kind in kinds:
            try:
                rec = download(kind, name, base, out_dir, args.timeout, args.retries,
                               args.base64, model_map, args.model)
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

    if args.json:
        (out_dir / "manifest.json").write_text(
            json.dumps({"source": base, "ok": records, "failed": failed},
                       ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n完成：成功 %d，失败 %d，输出目录 %s" % (len(records), len(failed), out_dir.resolve()))
    return 0 if records else 1


if __name__ == "__main__":
    sys.exit(main())
