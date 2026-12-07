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
# 真实出口 IP：来自 xray-knife 测活结果（--rip 默认开启）
# ---------------------------------------------------------------------------

def load_real_ips(path):
    """读取 xray-knife -x jsonl 输出，返回 {config链接: 真实出口IP}

    记录形如 {"config": "...", "ip": "1.2.3.4", "location": "US", ...}。
    真实出口 IP 比服务器 IP 更准（CDN/中转场景下两者可能不同国家）。
    """
    mapping = {}
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return mapping

    # 先尝试整体解析为 {"config": "ip"} 映射（probe_exit_ip.py 的 json 输出）
    text = "\n".join(lines).strip()
    if text.startswith("{") and text.endswith("}"):
        try:
            data = json.loads(text)
            # 仅当它是「节点链接 -> IP」的扁平映射时才整体使用；
            # 单行 jsonl 记录也是 dict（键为 link/ip/...），不能误判。
            if (isinstance(data, dict) and data
                    and not any(k in data for k in ("link", "config", "configLink"))):
                for k, v in data.items():
                    if "://" in str(k) and v and re.match(
                            r"^\d+\.\d+\.\d+\.\d+$", str(v)):
                        mapping[k] = v
                return mapping
        except Exception:
            pass  # 不是合并 JSON，按逐行 jsonl 处理

    # jsonl：每行一条记录
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        cfg = d.get("config") or d.get("configLink") or d.get("link")
        ip = d.get("ip")
        if cfg and ip and re.match(r"^\d+\.\d+\.\d+\.\d+$", str(ip)):
            mapping[cfg] = ip
    return mapping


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


def load_probed_ips(path):
    """读取 probe_exit_ip.py 的产出：{节点链接: 出口IP}"""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def classify(nodes, real_ips=None, workers=16):
    """把节点按归属地分组，返回 {国家代码: [节点...]}

    优先使用测活时拿到的真实出口 IP（real_ips），
    缺省时回退到链接里声明的服务器地址。
    """
    cache = load_cache()
    real_ips = real_ips or {}
    servers = {}
    from_real = 0
    for link in nodes:
        host = real_ips.get(link)
        if host:
            from_real += 1
        else:
            host, _ = extract_server(link)
        if host:
            servers.setdefault(host, []).append(link)
    if real_ips:
        print(f"其中 {from_real} 个节点使用真实出口 IP 分类")

    todo = [ip for ip in servers
            if ip not in cache and re.match(r"^\d+\.\d+\.\d+\.\d+$", ip)]
    print(f"共 {len(servers)} 个地址，其中 {len(todo)} 个需查询归属地")

    if todo:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for ip, code in zip(todo, ex.map(_lookup_one, todo)):
                cache[ip] = code or UNKNOWN
        save_cache(cache)

    # 无法确认归属地的节点直接丢弃：
    # 这类节点连 5 个不同的 IP 查询站都访问不了，实际可用性极差，
    # 保留下来只会污染代理池。
    groups = {}
    dropped_links = 0
    dropped_hosts = 0
    for host, links in servers.items():
        code = cache.get(host)
        if not code:
            dropped_hosts += 1
            dropped_links += len(links)
            continue
        groups.setdefault(code.upper(), []).extend(links)
    if dropped_links:
        print(f"丢弃 {dropped_links} 个节点（{dropped_hosts} 个地址无法确认归属地）")

    # all 只包含最终保留的节点
    kept = [link for links in groups.values() for link in links]
    groups["all"] = kept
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


def dump_unknown_nodes(nodes, real_ips, out_path):
    """导出拿到出口 IP 失败的节点，供 probe_exit_ip.py 逐个实测"""
    missing = [n for n in nodes if n not in real_ips]
    with open(out_path, "w", encoding="utf-8") as f:
        for n in missing:
            f.write(n + "\n")
    print(f"{len(missing)} 个节点未拿到出口 IP，已写入 {out_path}")
    return len(missing)


if __name__ == "__main__":
    import sys

    # 只导出待探测节点：python classify.py --dump-unknown result.txt results.jsonl unknown.txt
    if len(sys.argv) > 1 and sys.argv[1] == "--dump-unknown":
        with open(sys.argv[2], encoding="utf-8") as f:
            nodes = [ln.strip() for ln in f if ln.strip()]
        real = load_real_ips(sys.argv[3]) if len(sys.argv) > 3 else {}
        dump_unknown_nodes(nodes, real, sys.argv[4] if len(sys.argv) > 4 else "unknown.txt")
        sys.exit(0)

    src = sys.argv[1] if len(sys.argv) > 1 else "result.txt"
    results_jsonl = sys.argv[2] if len(sys.argv) > 2 else ""
    probed_json = sys.argv[3] if len(sys.argv) > 3 else ""

    with open(src, encoding="utf-8") as f:
        nodes = [ln.strip() for ln in f if ln.strip()]

    real_ips = load_real_ips(results_jsonl) if results_jsonl else {}
    probed = load_probed_ips(probed_json) if probed_json else {}
    real_ips.update({k: v for k, v in probed.items() if k not in real_ips})
    if real_ips:
        print(f"出口 IP 来源：xray-knife {len(load_real_ips(results_jsonl)) if results_jsonl else 0} 个，"
              f"额外探测 {len(probed)} 个，合计 {len(real_ips)} 个")

    groups = classify(nodes, real_ips)
    counts = write_proxies(groups)

    print(f"\n地区分布（共 {len(counts)} 个文件）")
    for code, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {code:<4} {n:>6}")
