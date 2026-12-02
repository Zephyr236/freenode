"""用代理实测出口 IP，补充 xray-knife --rip 探测失败的节点。

背景：xray-knife 的 --rip 固定访问 https://cloudflare.com/cdn-cgi/trace，
部分节点能连测试目标但访问不了该站，导致拿不到出口 IP。这里对这类节点
逐个用 xray-knife 起本地 SOCKS 代理，再经它访问多个 IP 查询站。

注意：不使用 DNS 解析服务器地址作为兜底——那只是入口地址，
与真实出口可能不在同一个国家。

用法：
  python probe_exit_ip.py <节点链接文件> <输出 json 文件> [并发数]

输出：{"<节点链接>": "<出口IP>", ...}
"""

import base64
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

# 多个 IP 查询站，任一返回即可
IP_ECHO_SITES = [
    "https://api.ipify.org",
    "https://ipinfo.io/ip",
    "https://ifconfig.me/ip",
    "https://icanhazip.com",
    "https://api.ip.sb/ip",
]

XRAY_KNIFE = "./xray-knife"
BASE_PORT = 12000


def _free_port(start):
    """找一个可用端口"""
    for port in range(start, start + 500):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("找不到可用端口")


def _probe_via_socks(port, timeout=10, auth=None):
    """经本地 SOCKS5 代理访问 IP 查询站

    xray-knife 的本地监听会随机生成用户名/密码，必须从启动日志中解析出来。
    """
    cred = f"{auth[0]}:{auth[1]}@" if auth else ""
    proxy = f"{cred}127.0.0.1:{port}"
    handler = urllib.request.ProxyHandler({
        "http": f"socks5h://{proxy}",
        "https": f"socks5h://{proxy}",
    })
    opener = urllib.request.build_opener(handler)
    for site in IP_ECHO_SITES:
        try:
            with opener.open(site, timeout=timeout) as r:
                ip = r.read(64).decode("utf-8", "ignore").strip()
                if ip and ip.count(".") == 3:
                    return ip
        except Exception:
            continue
    return None


def probe_one(link, port, start_wait=3.0, timeout=10):
    """为单个节点起本地代理并探测出口 IP"""
    try:
        logf = open(f"/tmp/probe_{port}.log", "w+")
        proc = subprocess.Popen(
            [XRAY_KNIFE, "proxy", "inbound", "-c", link, "-p", str(port),
             "-a", "127.0.0.1"],
            stdout=logf, stderr=subprocess.STDOUT,
        )
    except Exception:
        return None
    try:
        # xray-knife 的本地监听会随机生成凭据，但它也接受无认证连接时会失败。
        # 这里先等端口就绪，再尝试无认证；失败则从一次性的日志文件里取凭据重试。
        # 凭据在启动日志里以 base64 形式给出：socks://<b64(user:pass)>@127.0.0.1:port
        auth = None
        deadline = time.time() + start_wait
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            logf.seek(0)
            text = logf.read()
            m = re.search(r"socks://([A-Za-z0-9+/=]+)@127\.0\.0\.1", text)
            if m:
                try:
                    dec = base64.b64decode(m.group(1)).decode("utf-8", "ignore")
                    if ":" in dec:
                        u, _, p = dec.partition(":")
                        auth = (u, p)
                        break
                except Exception:
                    pass
            time.sleep(0.2)
        if proc.poll() is not None or not auth:
            return None
        time.sleep(0.5)
        return _probe_via_socks(port, timeout, auth)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()
        try:
            logf.close()
            os.remove(logf.name)
        except Exception:
            pass


def main(src, dst, workers=8):
    with open(src, encoding="utf-8") as f:
        links = [ln.strip() for ln in f if ln.strip()]
    print(f"待探测节点 {len(links)} 个，并发 {workers}")

    results = {}
    port_seq = [BASE_PORT]

    def task(link):
        # 每个线程分配独立端口
        with port_lock:
            port = _free_port(port_seq[0])
            port_seq[0] = port + 1
        ip = probe_one(link, port)
        if ip:
            results[link] = ip
            print(f"  OK {ip}  {link[:60]}")
        return ip

    import threading
    port_lock = threading.Lock()

    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for _ in ex.map(task, links):
            done += 1
            if done % 50 == 0:
                print(f"进度 {done}/{len(links)}，已解析 {len(results)}")

    with open(dst, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1, ensure_ascii=False)
    print(f"完成：{len(results)}/{len(links)} 个节点拿到出口 IP -> {dst}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 8)
