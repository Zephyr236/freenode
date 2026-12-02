import requests
import re
import datetime
import base64
import threading
import html as ht
from concurrent.futures import ThreadPoolExecutor
import os
MAX_WORKERS = min(32, os.cpu_count() * 4 + 1)

now = datetime.datetime.now()
lock = threading.Lock()
PROTOCOL = ["ss://", "trojan://", "vless://",
            "vmess://", "hysteria2://", "hysteria://", "ssr://",
            "tuic://", "anytls://", "socks://", "socks5://", "wireguard://",
            "hy2://"]
# http(s):// 也会出现在节点列表中（伪装成 http 代理），但绝大多数是网页链接，
# 这里显式排除，避免把普通 URL 当成节点。
EXCLUDE_PREFIX = ("http://", "https://")
SUBSCRIBE = []
URLS = [
    "https://raw.githubusercontent.com/free18/v2ray/refs/heads/main/v.txt",
    "https://raw.githubusercontent.com/snakem982/proxypool/main/source/v2ray-2.txt",
    "https://raw.githubusercontent.com/Pawdroid/Free-servers/main/sub",
    "https://raw.githubusercontent.com/ripaojiedian/freenode/main/sub",
    "https://raw.githubusercontent.com/a2470982985/getNode/main/v2ray.txt",
    "https://gist.githubusercontent.com/shaoyouvip/9dc3d23482fdc4a19e407a7e944782b8/raw/base64.txt",
    "https://dlconf.clashapps.cc/conf/c641d872-b44b-2b3e-b21e-6cd4997dd084.conf",
    "https://raw.githubusercontent.com/mfuu/v2ray/master/v2ray",
    "https://raw.githubusercontent.com/mahdibland/V2RayAggregator/refs/heads/master/Eternity.txt",
    "https://raw.githubusercontent.com/peasoft/NoMoreWalls/refs/heads/master/list.txt",
    "https://raw.githubusercontent.com/free18/v2ray/refs/heads/main/v.txt",
    "https://raw.githubusercontent.com/hello-world-1989/cn-news/main/end-gfw-together",
    "https://raw.githubusercontent.com/ggborr/FREEE-VPN/refs/heads/main/1V2RAY",
    "https://raw.githubusercontent.com/hello-world-1989/v2-sub/refs/heads/main/end-gfw-together",
    "https://iwxf.netlify.app/",
    "https://raw.githubusercontent.com/ssrsub/ssr/refs/heads/master/v2ray",
    "https://raw.githubusercontent.com/Leon406/SubCrawler/refs/heads/main/sub/share/a11",
    "https://raw.githubusercontent.com/Misaka-blog/chromego_merge/refs/heads/main/sub/base64.txt",
    "https://links.bocchi2b.top/clash",
    "https://raw.githubusercontent.com/Flikify/Free-Node/refs/heads/main/v2ray.txt",
    "https://raw.githubusercontent.com/Barabama/FreeNodes/refs/heads/main/nodes/blues.txt",
    "https://github.com/Barabama/FreeNodes/raw/refs/heads/main/nodes/clashmeta.txt",
    "https://github.com/Barabama/FreeNodes/raw/refs/heads/main/nodes/ndnode.txt",
    "https://github.com/Barabama/FreeNodes/raw/refs/heads/main/nodes/nodefree.txt",
    "https://github.com/Barabama/FreeNodes/raw/refs/heads/main/nodes/nodev2ray.txt",
    "https://github.com/Barabama/FreeNodes/raw/refs/heads/main/nodes/v2rayshare.txt",
    "https://github.com/Barabama/FreeNodes/raw/refs/heads/main/nodes/wenode.txt",
    "https://github.com/Barabama/FreeNodes/raw/refs/heads/main/nodes/yudou66.txt",
    "https://github.com/hzcsure/hzcsure/raw/refs/heads/main/example.txt",
    "https://raw.githubusercontent.com/HakurouKen/free-node/main/public",
    "https://raw.githubusercontent.com/ermaozi/get_subscribe/main/subscribe/v2ray.txt",
    "https://raw.githubusercontent.com/vxiaov/free_proxies/refs/heads/main/links.txt",
    "https://raw.githubusercontent.com/ssrsub/ssr/refs/heads/master/hysteria.txt",
    "https://raw.githubusercontent.com/ssrsub/ssr/refs/heads/master/hysteria2.txt",
    "https://raw.githubusercontent.com/ssrsub/ssr/refs/heads/master/ss.txt",
    "https://raw.githubusercontent.com/ssrsub/ssr/refs/heads/master/ssr.txt",
    "https://raw.githubusercontent.com/ssrsub/ssr/refs/heads/master/trojan.txt",
    "https://raw.githubusercontent.com/ssrsub/ssr/refs/heads/master/vless.txt",
    "https://raw.githubusercontent.com/ssrsub/ssr/refs/heads/master/vmess.txt",
    "https://raw.githubusercontent.com/zhangkaiitugithub/passcro/main/speednodes.txt",
    "https://raw.githubusercontent.com/cook369/proxy-collect/main/dist/cfmeme/v2ray.txt",
    "https://raw.githubusercontent.com/cook369/proxy-collect/main/dist/jichangx/v2ray.txt",
    "https://raw.githubusercontent.com/cook369/proxy-collect/main/dist/nodefree/v2ray.txt",
    "https://raw.githubusercontent.com/cook369/proxy-collect/main/dist/oneclash/v2ray.txt",
    "https://raw.githubusercontent.com/cook369/proxy-collect/main/dist/yudou/v2ray.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no1.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no2.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no3.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no4.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no5.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no6.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no7.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no8.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no9.txt",
    "https://raw.githubusercontent.com/V2RAYCONFIGSPOOL/V2RAY_SUB/refs/heads/main/v2ray_configs_no10.txt",
    "https://raw.githubusercontent.com/iboxz/free-v2ray-collector/main/main/mix.txt",
    "https://raw.githubusercontent.com/MohammadBahemmat/V2ray-Collector/refs/heads/main/all_servers.txt",
    "https://raw.githubusercontent.com/roosterkid/openproxylist/refs/heads/main/V2RAY_BASE64.txt",
    "https://raw.githubusercontent.com/Pawdroid/Free-servers/refs/heads/main/sub",
    "https://raw.githubusercontent.com/cbusifabcap/daily_free_vpn/refs/heads/main/Z.txt",
    "https://raw.githubusercontent.com/0xRadikal/Free-v2ray-Configs/refs/heads/main/all/configs_base64.txt",
    "https://raw.githubusercontent.com/LalatinaHub/Mineral/master/result/nodes",
    "https://raw.githubusercontent.com/Leon406/SubCrawler/main/sub/share/vless",
    "https://raw.githubusercontent.com/Leon406/SubCrawler/main/sub/share/ss",
    "https://raw.githubusercontent.com/barry-far/V2ray-Config/main/All_Configs_Sub.txt",
    "https://raw.githubusercontent.com/mahdibland/V2RayAggregator/master/sub/sub_merge.txt",
    "https://raw.githubusercontent.com/ALIILAPRO/v2rayNG-Config/main/server.txt",
    "https://raw.githubusercontent.com/MhdiTaheri/V2rayCollector/main/sub/mix",
    "https://raw.githubusercontent.com/youfoundamin/V2rayCollector/main/mixed_iran.txt",
    "https://raw.githubusercontent.com/ermaozi/get_subscribe/main/subscribe/v2ray.txt",
    "https://raw.githubusercontent.com/peasoft/NoMoreWalls/master/list.txt",
    "https://raw.githubusercontent.com/free18/v2ray/main/v.txt",
    "https://raw.githubusercontent.com/ZywChannel/free/main/sub",
    "https://raw.githubusercontent.com/mahdibland/ShadowsocksAggregator/master/Eternity.txt",
    "https://raw.githubusercontent.com/roosterkid/openproxylist/main/V2RAY_BASE64.txt",
    "https://raw.githubusercontent.com/snakem982/proxypool/main/source/v2ray-2.txt"

]
WEBSITE_CRAWLER_SOURCES = [
    {
        "url": "https://www.mibei77.com/",
        "domain": "mm.mibei77.com"
    },
    {
        "url": "https://clashnodev2ray.github.io",
        "domain": "sfdr.zaixianyouxi.dpdns.org"
    },
    {
        "url": "https://wanzhuanmi.com/",
        "domain": "wanzhuanmi.cczzuu.top"
    },
    {
        "url": "https://www.freeclashnode.com",
        "domain": "node.freeclashnode.com",
    },
    {
        "url": "https://oneclash.cc/freenode",
        "domain": "oneclash.githubrowcontent.com"
    },
    {
        "url": "https://nodeclash.com",
        "domain": "node.nodeclash.com",
    },
    {
        "url": "https://v2rayshare.org",
        "domain": "node.v2rayshare.org",
    },
    {
        "url": "https://www.stairnode.com",
        "domain": "stairnode.cczzuu.top",
    },
    {
        "url": "https://naidounode.com/freenode",
        "domain": "naidounode.cczzuu.top",
    },
    {
        "url": "https://v2raynode.net/archives/category/freenode",
        "domain": "v2raynode.cczzuu.top"
    },
    {
        "url": "https://www.freev2raynode.com",
        "domain": "node.freev2raynode.com",
    },
    {
        "url": "https://clashgithub.net",
        "domain": "node.clashgithub.net",
    },
    {
        "url": "https://clashfreenode.com/",
        "domain": "clashfreenode.com",
    },
    {
        "url": "https://v2rayshare.net/",
        "domain": "v2rayshare.githubrowcontent.com",
    },
    {
        "url": "https://free.datiya.com",
        "domain": "free.datiya.com",
    }
]

TELEGRAM_SUBSCRIPTION_CHANNELS = [
    "https://t.me/s/wxdy666",
    "https://t.me/s/fq521",
    "https://t.me/s/jiedian_share",
    "https://t.me/s/fqzw9",
    "https://t.me/s/SSRSUB",
    "https://t.me/s/ccbaohe",
    "https://t.me/s/juzibaipiao",
    "https://t.me/s/dns68",
    "https://t.me/s/hkaa0",
    "https://t.me/s/SubscriptionShare",
    "https://t.me/s/dingyue_center",
    "https://t.me/s/freeVPNjd",
    "https://t.me/s/mfbp1"
]

DIRECT_SOURCE = [
    "https://t.me/s/zerobaipiao",
    "https://t.me/s/wxdy666",
    "https://t.me/s/ShareCentrePro",
    "https://t.me/s/JiedianSsr",
    "https://t.me/s/jiedianF",
    "https://t.me/s/mftizi",
    "https://t.me/s/freevpnatm",
    "https://t.me/s/vpn_3000",
    "https://t.me/s/ZDYZ2",
    "https://t.me/s/v2rayfree",
    "https://t.me/s/v2ray_t",
    "https://t.me/s/dingyue_center",
    "https://github.com/free-nodes/v2rayfree",
    "https://t.me/s/fq521",
    "https://t.me/s/jiedian_share",
    "https://t.me/s/fqzw9",
    "https://t.me/s/SSRSUB",
    "https://t.me/s/ccbaohe",
    "https://t.me/s/juzibaipiao",
    "https://t.me/s/dns68",
    "https://t.me/s/hkaa0",
    "https://t.me/s/SubscriptionShare",
    "https://t.me/s/freeVPNjd",
    "https://t.me/s/mfbp1"
]

date_format = [now.strftime("%Y年%m月%d日"), now.strftime(
    "%m.%d"), now.strftime("%m月%d日"), f"{now.month}月{now.day}日"]
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/54.0.2840.99 Safari/537.36"}
session = requests.Session()
session.headers.update(headers)

# 预编译所有正则表达式
P_TAG_PATTERN = re.compile(r'<p*>.*?</p>', re.DOTALL)
CODE_TAG_PATTERN = re.compile(r'<code>.*?</code>', re.DOTALL)
URL_PATTERN = re.compile(r'http.*?txt', re.DOTALL)
A_TAG_PATTERN = re.compile(r'<a[^r][^>]*>.*?</a>', re.DOTALL)
HREF_PATTERN_QUOTE = re.compile(r'href=[\'"].*?[\'"]', re.DOTALL)
HREF_PATTERN_SPACE = re.compile(r'href=.*? ', re.DOTALL)
PROTOCOL_PATTERN = re.compile(f'(?:{"|".join(re.escape(p) for p in PROTOCOL)}).*?[ \\n<]', re.DOTALL)

def base64_decode(text):
    if any(i in text for i in PROTOCOL):
        return text
    else:
        missing_padding = len(text) % 4
        if missing_padding != 0:
            text += '=' * (4 - missing_padding)
        decoded_data = base64.b64decode(text)
        return decoded_data.decode('utf-8')


def p_extract(html):
    matches = P_TAG_PATTERN.findall(html)
    matches1 = CODE_TAG_PATTERN.findall(html)
    return matches + matches1


def find_urls(string):
    return URL_PATTERN.findall(string)


def subscribe_extract(matches, domain):
    count = 0
    for i in matches:
        if domain in i:
            url = find_urls(i)
            if url:
                URLS.append(url[0])
                # print(url[0])
                count = count+1
    return count


def url_extract(html):
    return A_TAG_PATTERN.findall(html)


def today_url(matches):
    for i in matches:
        if any(date in i for date in date_format):
            href = HREF_PATTERN_QUOTE.findall(i)
            if len(href) == 0:
                href = HREF_PATTERN_SPACE.findall(i)
                return href[0][5:-1]
            return href[0][6:-1]
    return None


def web_crawler(i):
    response = session.get(url=i['url'], headers=headers)
    response.encoding = response.apparent_encoding
    matches = url_extract(response.text)
    # print(response.text)
    # print(matches)
    url = today_url(matches)
    if url and not url.startswith("http"):
        url = i['url'] + url
    # print(url)
    response = session.get(url=url, headers=headers)
    matches = p_extract(response.text)
    # print(matches)
    count = subscribe_extract(matches, i['domain'])
    print(i['domain'], count)


def tg_base64_decode(url, count):
    # print(url)
    try:
        response = session.get(url=url, headers=headers,timeout=10)
        if response.status_code != 200:
            return None
        response.encoding = response.apparent_encoding
        text = response.text
    except Exception as e:
        # print("error:", e)
        return None
    if "<" in text or "{" in text or "proxies:" in text:
        # print("html",text[:20])
        return None

    if any(i in text for i in PROTOCOL):
        # print("raw",text[:20])
        count[0] = count[0]+1
        URLS.append(url)
        return text
    else:
        missing_padding = len(text) % 4
        if missing_padding != 0:
            text += '=' * (4 - missing_padding)
        decoded_data = base64.b64decode(text)
        # print("decode",text[:20])
        count[0] = count[0]+1
        URLS.append(url)
        return decoded_data.decode('utf-8')


def all_url(matches):
    count = [0]
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        for i in matches:
            if "http" not in i:
                continue
            if "</a>" in i:
                href = HREF_PATTERN_QUOTE.findall(i)
                if href and "t.me" not in href[0][6:-1] and "telegram" not in href[0][6:-1]:
                    executor.submit(tg_base64_decode, href[0][6:-1], count)
            else:
                executor.submit(tg_base64_decode, i[6:-7], count)
    return count[0]


def tg_url_extract(html):
    matches = A_TAG_PATTERN.findall(html)
    matches1 = CODE_TAG_PATTERN.findall(html)
    return matches + matches1


def tg_crawler(i):
    response = session.get(url=i, headers=headers, timeout=10)
    response.encoding = response.apparent_encoding
    matches = tg_url_extract(response.text)
    count = all_url(matches)
    print(i, count)


def find_subscribe(url):
    count = 0
    response = session.get(url=url, headers=headers)
    response.encoding = response.apparent_encoding
    html = response.text
    matches_all = PROTOCOL_PATTERN.findall(html)
    for i in matches_all:
        if len(i) > 20:
            # print(i.strip().replace("<",""))
            subscribe = ht.unescape(i.strip().replace("<", ""))
            SUBSCRIBE.append(subscribe)
            count = count+1
    print(url, count)


# ---------------------------------------------------------------------------
# indiavpn.github.io：每天更新，节点以 base64 形式存放在 uploads/YYYY/MM/N-YYYYMMDD.txt
# 编号 0..4 为互不重叠的批次，必须全部抓取；另有 uploads/YYYY/MM/YYYYMMDD.json
# （xray/sing-box 配置）可作为补充。
# ---------------------------------------------------------------------------
INDAVPN_REPO = "https://raw.githubusercontent.com/indiavpn/indiavpn.github.io/main"
INDAVPN_BATCHES = range(5)   # 0..4


def _indiavpn_fetch(url, timeout=20):
    """抓取 URL 并尝试 base64 解码（本源普遍是 base64 编码的节点列表）"""
    try:
        r = session.get(url, headers=headers, timeout=timeout)
        if r.status_code != 200 or not r.text.strip():
            return None
        text = r.text.strip()
        # 已是明文节点列表则直接返回
        if any(p in text for p in PROTOCOL):
            return text
        # 否则按 base64 解码（可能一次或两次）
        for _ in range(2):
            missing = len(text) % 4
            if missing:
                text += "=" * (4 - missing)
            try:
                text = base64.b64decode(text).decode("utf-8", "ignore")
            except Exception:
                return None
            if any(p in text for p in PROTOCOL):
                return text
        return text if any(p in text for p in PROTOCOL) else None
    except Exception:
        return None


def collect_indiavpn(file):
    """抓取 indiavpn 最新一天的节点。

    源每天更新，日期用当天；若当天尚未生成则回退到前一天。
    返回写入的节点数。
    """
    total = 0
    for days_back in range(3):
        day = now - datetime.timedelta(days=days_back)
        stamp = day.strftime("%Y%m%d")
        yyyy, mm = day.strftime("%Y"), day.strftime("%m")
        got = 0
        for n in INDAVPN_BATCHES:
            url = f"{INDAVPN_REPO}/uploads/{yyyy}/{mm}/{n}-{stamp}.txt"
            text = _indiavpn_fetch(url)
            if not text:
                continue
            with lock:
                for line in text.splitlines():
                    line = line.strip()
                    if line and any(line.startswith(p) for p in PROTOCOL):
                        file.write(line + "\n")
                        got += 1
        if got:
            print(f"[indiavpn] {stamp} 抓到 {got} 条")
            total += got
            break
        print(f"[indiavpn] {stamp} 无数据，回退前一天")
    if total == 0:
        print("[indiavpn] 最近 3 天均无数据")
    return total


def save(url, file):
    response = session.get(url=url, headers=headers)
    response.encoding = response.apparent_encoding
    subscribe = base64_decode(response.text)
    with lock:
        print(url, subscribe[:20] if subscribe else "Empty response")
        file.write(subscribe+"\n")


if __name__ == '__main__':
    # 每次运行前清空中间文件，避免死节点跨轮次累积（原实现用 "a" 追加，只增不减）
    for stale in ("subscribe", "nodes.txt"):
        try:
            os.remove(stale)
        except FileNotFoundError:
            pass

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        for i in WEBSITE_CRAWLER_SOURCES:
            executor.submit(web_crawler, i)

        for i in TELEGRAM_SUBSCRIPTION_CHANNELS:
            executor.submit(tg_crawler, i)

        for i in DIRECT_SOURCE:
            executor.submit(find_subscribe, i)

    # "w" 覆盖写：本轮采集的原始订阅内容
    with open("subscribe", "w", encoding="utf-8") as file:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = [executor.submit(save, i, file) for i in URLS]
            # indiavpn 每天更新，单独抓取并写入同一文件
            futures.append(executor.submit(collect_indiavpn, file))
            # 等待全部完成后再写直连订阅，避免与线程内的写入交错
            for f in futures:
                try:
                    f.result()
                except Exception as e:
                    print(f"采集任务异常: {e}")

        for i in SUBSCRIBE:
            file.write(i + "\n")

    # 去重后写出明文节点列表 nodes.txt（供 xray-knife 读取）
    seen = set()
    with open("subscribe", "r", encoding="utf-8") as input_file:
        for i in input_file:
            line = i.strip()
            if (line and line not in seen
                    and not line.startswith(EXCLUDE_PREFIX)
                    and any(line.startswith(p) for p in PROTOCOL)):
                seen.add(line)

    # 排序输出，使 CI 的 diff 稳定、便于人工排查
    with open("nodes.txt", "w", encoding="utf-8") as output:
        for line in sorted(seen):
            output.write(line + "\n")

    print(f"去重后共 {len(seen)} 个节点，已写入 nodes.txt")
