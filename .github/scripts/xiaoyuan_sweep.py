#!/usr/bin/env python3
"""小元邀请码候选收集（GitHub Actions 每10分钟跑）。

只收集、不上站：从搜索引擎公开结果里提取紧挨着「邀请码」字样的
5位字母数字混合串，过滤骂人谐音/品牌词后写入 xiaoyuan/candidates.json。
真假由阿娇心跳核对后才进 data.json 上站。宁可少也不能多。
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CANDIDATES = os.path.join(ROOT, "xiaoyuan", "candidates.json")

QUERIES = ["小元邀请码 分享", "腾讯小元 邀请码", "小元邀请码 送 先到先得"]
ENGINES = [
    ("duckduckgo", "https://lite.duckduckgo.com/lite/?q={q}"),
    ("bing", "https://www.bing.com/search?q={q}&setlang=zh-CN"),
]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

BAD = ["JB", "SB", "CNM", "NMSL", "TMD", "2B", "NC", "MLGB", "NMB", "DSB",
       "TNND", "RNM", "NND", "NMD", "CAO", "FUCK", "SHIT",
       "91", "78", "13", "27", "38", "69", "250", "V50", "KFC", "OPENAI", "CLOUD"]
# 紧挨着「邀请码/体验码」出现的5位串，中间最多隔12个非字母数字字符
PATTERNS = [
    re.compile(r"(?:邀请码|体验码)[^A-Za-z0-9]{0,12}([A-Za-z0-9]{5})(?![A-Za-z0-9])"),
    re.compile(r"(?<![A-Za-z0-9])([A-Za-z0-9]{5})[^A-Za-z0-9]{0,12}(?:邀请码|体验码)"),
]


def valid(code):
    if not re.fullmatch(r"[A-Z0-9]{5}", code):
        return False
    if not (any(c.isalpha() for c in code) and any(c.isdigit() for c in code)):
        return False  # 纯字母/纯数字不收，格式未证实前宁缺毋滥
    if len(set(code)) == 1:
        return False
    return not any(b in code for b in BAD)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "ignore")


def to_text(raw):
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw))


def extract(text):
    found = {}
    for pat in PATTERNS:
        for m in pat.finditer(text):
            code = m.group(1).upper()
            if valid(code) and code not in found:
                start = max(0, m.start() - 40)
                found[code] = text[start:m.end() + 40].strip()
    return found


def main():
    now = datetime.now(timezone.utc)
    try:
        with open(CANDIDATES, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {"note": "候选码池：自动收集、未经核对，不代表能用。核对上站见 data.json。",
                "lastSweepUtc": None, "candidates": []}
    by_code = {c["code"]: c for c in data.get("candidates", [])}
    before = json.dumps(data.get("candidates", []), sort_keys=True)

    hits = 0
    for query in QUERIES:
        for engine, tpl in ENGINES:
            url = tpl.format(q=urllib.parse.quote(query))
            try:
                text = to_text(fetch(url))
            except Exception as e:
                print(f"[warn] {engine} {query}: {e}", file=sys.stderr)
                continue
            for code, snippet in extract(text).items():
                hits += 1
                if code not in by_code:
                    by_code[code] = {
                        "code": code,
                        "foundAtUtc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "source": f"{engine} 搜索「{query}」",
                        "snippet": snippet[:160],
                    }
                    print(f"[new] {code} via {engine} {query}")

    cutoff = now - timedelta(hours=72)
    kept = []
    for c in by_code.values():
        try:
            t = datetime.strptime(c["foundAtUtc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if t >= cutoff:
            kept.append(c)
    kept.sort(key=lambda c: c["foundAtUtc"], reverse=True)
    data["candidates"] = kept[:200]
    data["lastSweepUtc"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    after = json.dumps(data["candidates"], sort_keys=True)
    # 只有候选增减才写文件，避免每10分钟一个空提交；lastSweep 随写文件更新
    if after != before or not os.path.exists(CANDIDATES):
        with open(CANDIDATES, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[done] hits={hits} candidates={len(data['candidates'])} file updated")
    else:
        print(f"[done] hits={hits} candidates={len(data['candidates'])} no change")


if __name__ == "__main__":
    main()
