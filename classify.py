"""按国家/地区对节点分类。

与 DeadpoolPlus 的做法一致：
  - 分类依据是**服务器 IP 的真实归属地**，而不是节点名里的国旗 emoji
    （机场常标错，或标的是落地节点而非入口节点）
  - 输出到 proxies/ 目录，all 为总表，其余以 ISO 3166-1 alpha-2 代码命名
  - 归属地查询多服务并行，结果缓存到 geo_cache.json

支持解析的协议：ss / ssr / vmess / vless / trojan / hysteria / hysteria2 / tuic
"""

import base64
import json
import os
import re
import socket
import urllib.request
import urllib.parse
import ssl
from concurrent.futures import ThreadPoolExecutor

PROXY_DIR = "proxies"
GEO_CACHE = "geo_cache.json"
UNKNOWN = "ZZ"

# 归属地查询服务：均为单 IP 查询，多服务并行分摊流量
GEO_APIS = [
    ("country.is", "https://api.country.is/{ip}", lambda d: d.get("country")),
    ("ipwho.is", "https://ipwho.is/{ip}", lambda d: d.get("country_code")),
    ("ipapi.is", "https://api.ipapi.is/?q={ip}", lambda d: _ipapi_is_code(d)),
    ("iplocation.net", "https://api.iplocation.net/?ip={ip}", lambda d: d.get("country_code2")),
]

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"


def _ipapi_is_code(d):
    c = d.get("location", {}) or {}
    return c.get("country_code") or c.get("country")


# ---------------------------------------------------------------------------
# 从节点链接中提取服务器地址
# ---------------------------------------------------------------------------

def _split_host_port(s):
    """从 'host:port' 或带参数的字符串中取出 (host, port)"""
    s = s.strip()
    # 去掉 query/fragment
    s = s.split("?")[0].split("#")[0].split("/")[0]
    # 去掉 userinfo
    if "@" in s:
        s = s.rsplit("@", 1)[1]
    if s.startswith("["):  # IPv6
        end = s.find("]")
        if end > 0:
            host = s[1:end]
            rest = s[end + 1:].lstrip(":")
            return host, rest
        return None, None
    if ":" not in s:
        return None, None
    host, _, port = s.rpartition(":")
    return host, port


def _b64decode_any(s):
    s = s.strip().replace("-", "+").replace("_", "/")
    s += "=" * (-len(s) % 4)
    try:
        return base64.b64decode(s).decode("utf-8", "ignore")
    except Exception:
        return ""


def extract_server(link):
    """返回 (host, port)，解析失败返回 (None, None)"""
    link = link.strip()
    if "://" not in link:
        return None, None
    scheme, rest = link.split("://", 1)
    scheme = scheme.lower()

    if scheme == "vmess":
        # vmess://<base64 JSON>
        payload = rest.split("#")[0]
        decoded = _b64decode_any(payload)
        if not decoded:
            return None, None
        try:
            d = json.loads(decoded)
            return d.get("add"), d.get("port")
        except Exception:
            return None, None

    if scheme == "ssr":
        # ssr://<base64(host:port:protocol:method:obfs:base64pass/?params)>
        decoded = _b64decode_any(rest.split("#")[0].split("/")[0])
        if not decoded or ":" not in decoded:
            return None, None
        parts = decoded.split(":")
        if len(parts) >= 2:
            return parts[0], parts[1]
        return None, None

    if scheme == "ss":
        body = rest.split("#")[0]
        if "@" in body:
            # 标准形态：method:password@host:port
            return _split_host_port(body)
        # 旧形态：base64(method:password@host:port)
        decoded = _b64decode_any(body.split("?")[0])
        if "@" in decoded:
            return _split_host_port(decoded)
        return None, None

    # vless / trojan / hysteria / hysteria2 / tuic 等：scheme://user@host:port?...
    return _split_host_port(rest)


# ---------------------------------------------------------------------------
# 归属地查询（多服务并行 + 缓存）
# ---------------------------------------------------------------------------

def _http_get(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as r:
        return r.read().decode("utf-8", "ignore")


def _lookup_one(ip):
    """依次尝试多个服务，返回国家代码或 None"""
    for _, tpl, extract in GEO_APIS:
        try:
            data = json.loads(_http_get(tpl.format(ip=ip)))
            code = extract(data)
            if code and len(str(code)) == 2:
                return str(code).upper()
        except Exception:
            continue
    return None


def load_cache(path=GEO_CACHE):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(cache, path=GEO_CACHE):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=1, sort_keys=True)


def classify(nodes, workers=16):
    """把节点按服务器 IP 归属地分组，返回 {国家代码: [节点...]}"""
    cache = load_cache()
    servers = {}
    for link in nodes:
        host, _ = extract_server(link)
        if host:
            servers.setdefault(host, []).append(link)

    todo = [ip for ip in servers if ip not in cache and re.match(r"^\d+\.\d+\.\d+\.\d+$", ip)]
    print(f"共 {len(servers)} 个服务器地址，其中 {len(todo)} 个需查询归属地")

    if todo:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for ip, code in zip(todo, ex.map(_lookup_one, todo)):
                cache[ip] = code or UNKNOWN
        save_cache(cache)

    groups = {}
    for host, links in servers.items():
        code = (cache.get(host) or UNKNOWN).upper()
        groups.setdefault(code, []).extend(links)
    groups["all"] = list(nodes)
    return groups


def write_proxies(groups, out_dir=PROXY_DIR):
    """写出 proxies/all 与 proxies/<CC>，并清理过期文件"""
    os.makedirs(out_dir, exist_ok=True)
    for name in os.listdir(out_dir):
        p = os.path.join(out_dir, name)
        if os.path.isfile(p):
            os.remove(p)

    counts = {}
    for code, links in groups.items():
        uniq = sorted(set(links))
        tmp = os.path.join(out_dir, code + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            for link in uniq:
                f.write(link + "\n")
        os.replace(tmp, os.path.join(out_dir, code))
        counts[code] = len(uniq)
    return counts


if __name__ == "__main__":
    import sys

    src = sys.argv[1] if len(sys.argv) > 1 else "result.txt"
    with open(src, encoding="utf-8") as f:
        nodes = [ln.strip() for ln in f if ln.strip()]

    groups = classify(nodes)
    counts = write_proxies(groups)

    print(f"\n地区分布（共 {len(counts)} 个文件）")
    for code, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {code:<4} {n:>6}")
