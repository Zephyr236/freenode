"""从 xray-knife 的 jsonl 测活结果中派生纯链接列表。

jsonl 每行形如：
  {"config": "vless://...", "ip": "1.2.3.4", "location": "US", "delay": 120, ...}
只保留 config 字段，去重后写出，供 v2.txt 订阅使用。
"""

import json
import sys


def main(src="results.jsonl", dst="result.txt"):
    seen, out = set(), []
    try:
        f = open(src, encoding="utf-8")
    except FileNotFoundError:
        open(dst, "w", encoding="utf-8").close()
        print(f"{src} 不存在，写出空文件")
        return
    with f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            cfg = d.get("config") or d.get("configLink") or d.get("link")
            if not cfg or cfg in seen:
                continue
            seen.add(cfg)
            out.append(cfg)
    with open(dst, "w", encoding="utf-8") as w:
        w.write("\n".join(out) + ("\n" if out else ""))
    print(f"从 {src} 派生 {len(out)} 条链接 -> {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
