"""出口 IP 纯净度检测。

思路参考 xykt/IPQuality 与 zouchenzhen/proxy-audit：
  - 风险分取多源最大值（任一源标记为代理/机房即扣分）
  - IP 类型分 mobile / residential / proxy / datacenter
  - 只有「非代理、非机房、风险低」的出口才算高纯净

数据源全部免费、无需 API Key，并按成本分层：
  1. ip-api.com   批量查询（100 条/请求，45 次/分）——覆盖全部 IP，粗筛
  2. ip2location.io 单条查询 is_proxy ——只复核粗筛通过的少数 IP
  3. scamalytics.com 网页 Fraud Score ——同上，只复核候选

阈值（与 proxy-audit 的 risk_level 对齐）：
  risk = max(ip-api 代理 85 / 机房 60, ip2location 代理 80, scamalytics 分数)
  高纯净 = 非代理 ∧ 非机房 ∧ risk < 40 ∧ 非移动网络误判

用法：
  python purity.py <节点列表文件> <输出文件>     # 输出高纯净节点
"""

import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

PURITY_CACHE = "purity_cache.json"
# IPsum 黑名单（30+ 公开恶意 IP 列表的汇总，每日更新）
IPSUM_URL = "https://raw.githubusercontent.com/stamparm/ipsum/master/levels/1.txt"
# 纯净度是动态的（滥用举报、名单更新、IP 重新分配），缓存必须过期重测。
# 地理位置几乎不变，所以 geo_cache 可以长期缓存，而这里不能。
PURITY_TTL_HOURS = float(os.environ.get("PURITY_TTL_HOURS", "6"))

# 机房/云厂商 ASN 关键词，用于在 ip-api 未标记时补充判定
HOSTING_KEYWORDS = (
    "hosting", "cloud", "datacenter", "data center", "server", "vps",
    "digitalocean", "vultr", "linode", "ovh", "hetzner", "contabo",
    "amazon", "google", "microsoft", "oracle", "alibaba", "tencent",
    "leaseweb", "choopa", "franTech", "psychz", "colocation",
)


def load_real_ips(path):
    """读取 xray-knife jsonl 中的真实出口 IP，返回 {节点链接: IP}"""
    mapping = {}
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return mapping

    stripped = text.strip()
    # 扁平映射格式（probe_exit_ip.py 产出）：{"节点链接": "IP"}
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            data = json.loads(stripped)
            if isinstance(data, dict) and not any(
                    k in data for k in ("link", "config", "configLink")):
                for k, v in data.items():
                    if "://" in str(k) and v and re.match(
                            r"^\d+\.\d+\.\d+\.\d+$", str(v)):
                        mapping[k] = v
                return mapping
        except Exception:
            pass  # 不是单个 JSON 对象，按逐行 jsonl 处理

    # jsonl：每行一条记录
    for line in stripped.splitlines():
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


def load_ipsum_blacklist(url=IPSUM_URL, timeout=60, retries=3):
    """每次运行都重新下载最新黑名单（绝不使用过期副本）。

    返回 IP 集合；全部重试失败时返回 None，调用方应据此跳过 pure 输出。
    """
    for attempt in range(retries):
        text = _curl(url, timeout)
        bl = set()
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            ip = line.split()[0]
            if ip.count(".") == 3 or ":" in ip:
                bl.add(ip)
        if bl:
            print(f"[purity] 已加载 IPsum 黑名单 {len(bl)} 条（本轮最新）")
            return bl
        if attempt < retries - 1:
            time.sleep(2)
    print("[purity] IPsum 黑名单下载失败，本轮不输出高纯净列表")
    return None


def _host_of(line):
    m = re.search(r"@([^:/?#]+):\d+", line) or re.search(
        r"://(?:[^@/]*@)?([^:/?#]+):\d+", line)
    return m.group(1) if m else None


def _curl(url, timeout=15, post=None):
    cmd = ["curl", "-sL", "-m", str(timeout), "-A", "Mozilla/5.0"]
    if post is not None:
        cmd += ["-X", "POST", "-H", "Content-Type: application/json", "-d", post]
    cmd.append(url)
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout + 5).stdout.decode("utf-8", "ignore")
    except Exception:
        return ""


def _ipapi_batch(ips):
    """ip-api 批量查询，返回 {ip: {proxy,hosting,mobile,isp,as}}"""
    out = {}
    for i in range(0, len(ips), 100):
        batch = ips[i:i + 100]
        body = json.dumps(batch)
        text = _curl(
            "http://ip-api.com/batch?fields=status,query,proxy,hosting,mobile,isp,as,countryCode",
            30, body)
        try:
            arr = json.loads(text)
        except Exception:
            time.sleep(2)
            continue
        for r in arr:
            if r.get("status") == "success":
                out[r["query"]] = r
        time.sleep(1.6)  # 45 次/分限制
    return out


def _ip2location(ip):
    try:
        d = json.loads(_curl(f"https://api.ip2location.io/?ip={ip}", 10))
        return bool(d.get("is_proxy"))
    except Exception:
        return None


def _scamalytics(ip):
    """解析 scamalytics 页面的 Fraud Score（0-100）"""
    html = _curl(f"https://scamalytics.com/ip/{ip}", 15)
    m = re.search(r"Fraud Score:\s*(\d+)", html)
    if not m:
        return None
    try:
        return int(m.group(1))
    except Exception:
        return None


def _looks_like_hosting(isp, asn):
    s = f"{isp or ''} {asn or ''}".lower()
    return any(k in s for k in HOSTING_KEYWORDS)


def check_ip(ip, rec, deep=True, blacklist=None):
    """计算单个 IP 的纯净度，返回结果字典"""
    proxy = bool(rec.get("proxy"))
    hosting = bool(rec.get("hosting"))
    mobile = bool(rec.get("mobile"))
    isp = rec.get("isp") or ""
    asn = rec.get("as") or ""

    risk = 0
    reasons = []
    blacklisted = bool(blacklist and ip in blacklist)
    if blacklisted:
        # 出现在 IPsum 黑名单：直接判为不纯净
        risk = max(risk, 95)
        reasons.append("ipsum:blacklist")
    if proxy:
        risk = max(risk, 85)
        reasons.append("ip-api:proxy")
    if hosting:
        risk = max(risk, 60)
        reasons.append("ip-api:hosting")
    if _looks_like_hosting(isp, asn):
        risk = max(risk, 55)
        reasons.append("asn:hosting")

    ip2p = None
    scam = None
    confirmed = True
    # 只对粗筛通过的 IP 做多源复核，节省免费额度
    if deep and not proxy and not hosting:
        ip2p = _ip2location(ip)
        scam = _scamalytics(ip)
        # 两个复核源都失败时无法断言纯净，本轮判否且不写缓存，下轮重试
        confirmed = (ip2p is not None) or (scam is not None)
        if ip2p:
            risk = max(risk, 80)
            reasons.append("ip2location:proxy")
        if isinstance(scam, int):
            risk = max(risk, scam)
            if scam >= 40:
                reasons.append(f"scamalytics:{scam}")

    if mobile:
        ip_type = "mobile"
    elif hosting:
        ip_type = "datacenter"
    elif proxy or ip2p:
        ip_type = "proxy"
    else:
        ip_type = "residential_or_business"

    level = "high" if risk >= 75 else "medium" if risk >= 40 else "low"
    pure = (not proxy) and (not hosting) and (not ip2p) and risk < 40 and confirmed and not blacklisted
    return {
        "ip": ip,
        "confirmed": confirmed,
        "risk": risk,
        "level": level,
        "type": ip_type,
        "pure": pure,
        "reasons": reasons,
        "isp": isp,
        "asn": asn,
        "mobile": mobile,
        "country": rec.get("countryCode"),
    }


def _is_fresh(entry, now=None):
    """缓存是否在 TTL 内；缺少时间戳的旧格式视为过期"""
    ts = entry.get("checked_at") if isinstance(entry, dict) else None
    if not isinstance(ts, (int, float)):
        return False
    return (now or time.time()) - ts < PURITY_TTL_HOURS * 3600


def load_cache(path=PURITY_CACHE):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(cache, path=PURITY_CACHE):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=1, sort_keys=True)


def analyze(nodes, deep=True, workers=8, real_ips=None):
    """返回 (pure_nodes, stats)

    优先使用测活时拿到的真实出口 IP（real_ips），缺失时回退节点地址。
    """
    real_ips = real_ips or {}

    def exit_ip(line):
        ip = real_ips.get(line)
        if ip:
            return ip
        return _host_of(line)

    ip_set = set()
    for line in nodes:
        h = exit_ip(line)
        if h and re.match(r"^\d+\.\d+\.\d+\.\d+$", h):
            ip_set.add(h)

    cache = load_cache()
    now = time.time()
    blacklist = load_ipsum_blacklist()
    if blacklist is None:
        # 拿不到最新黑名单时宁可本轮不产出，也不放过可能已被拉黑的 IP
        return [], {"total_ips": len(ip_set), "pure_ips": 0,
                    "pure_nodes": 0, "total_nodes": len(nodes)}
    todo = sorted(ip for ip in ip_set
                  if ip not in cache or not _is_fresh(cache[ip], now))
    stale = sum(1 for ip in ip_set if ip in cache and not _is_fresh(cache[ip], now))
    print(f"共 {len(ip_set)} 个出口 IP，{len(todo)} 个需检测"
          f"（其中 {stale} 个缓存已超过 {PURITY_TTL_HOURS:g}h）")

    if todo:
        recs = _ipapi_batch(todo)
        # 粗筛通过的才做多源复核
        cand = [ip for ip, r in recs.items()
                if not r.get("proxy") and not r.get("hosting")]
        print(f"ip-api 粗筛通过 {len(cand)}/{len(recs)}，开始多源复核")

        results = {}
        for ip, r in recs.items():
            if ip not in cand:
                results[ip] = check_ip(ip, r, deep=False, blacklist=blacklist)
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for ip, res in zip(cand, ex.map(
                    lambda i: check_ip(i, recs[i], deep=deep, blacklist=blacklist), cand)):
                results[ip] = res

        # 深检未完成的 IP 不写入缓存，下一轮重试
        for ip, res in results.items():
            if res.get("confirmed", True):
                res["checked_at"] = int(now)
                cache[ip] = res
        save_cache(cache)

    pure_ips = {ip for ip, r in cache.items()
                if r.get("pure") and _is_fresh(r, now) and ip not in blacklist}
    pure_nodes = [n for n in nodes if exit_ip(n) in pure_ips]

    stats = {
        "total_ips": len(ip_set),
        "pure_ips": len(pure_ips & ip_set),
        "pure_nodes": len(pure_nodes),
        "total_nodes": len(nodes),
    }
    return pure_nodes, stats


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "result.txt"
    dst = sys.argv[2] if len(sys.argv) > 2 else "pure.txt"
    results_jsonl = sys.argv[3] if len(sys.argv) > 3 else ""
    with open(src, encoding="utf-8") as f:
        nodes = [ln.strip() for ln in f if ln.strip()]
    real = load_real_ips(results_jsonl) if results_jsonl else {}
    if real:
        print(f"使用 {len(real)} 个真实出口 IP 参与纯净度检测")
    pure, stats = analyze(nodes, real_ips=real)
    # 原子写
    tmp = dst + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for n in sorted(set(pure)):
            f.write(n + "\n")
    os.replace(tmp, dst)
    print(f"高纯净：{stats['pure_nodes']}/{stats['total_nodes']} 个节点"
          f"（{stats['pure_ips']}/{stats['total_ips']} 个出口 IP）-> {dst}")
