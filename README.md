# 每日免费节点分享

抓取合并互联网上的公开节点，测活后作为 v2ray 订阅链接。

## 订阅地址

- 全部节点（按延迟排序）：`https://raw.githubusercontent.com/Zephyr236/freenode/refs/heads/main/v2.txt`

## 按国家/地区分类

`proxies/` 目录下按 ISO 3166-1 alpha-2 代码分文件，`all` 为总表：

```
proxies/
├── all    # 全部节点
├── US     # 美国
├── JP     # 日本
├── HK     # 香港
├── SG     # 新加坡
└── ZZ     # 归属地未知
```

```bash
curl -O https://raw.githubusercontent.com/Zephyr236/freenode/main/proxies/US
```

> 分类依据是**真实出口 IP 的归属地**，不是节点名里的国旗 emoji（机场常标错）。
>
> 出口 IP 的获取优先使用测活结果：xray-knife 的 `--rip` 会让每个节点实际发起请求，
> 记录其访问互联网时的出口 IP（`results.jsonl` 中的 `ip` 字段），比链接里声明的
> 服务器地址更准 —— CDN、中转、链式代理场景下两者可能不在同一个国家。
> 取不到时才回退到链接中的服务器地址。
>
> **不使用 DNS 解析兜底**：服务器地址只是入口，与真实出口可能不在同一国家。
> 对 `--rip` 探测失败的节点，会用 xray-knife 逐个起本地代理，
> 再经它访问 ipify / ipinfo / ifconfig.me / icanhazip / ip.sb 等站点取出口 IP。
> 只有这些站点全部失败的节点才归入 `ZZ`。
>
> 归属地查询结果缓存在 `geo_cache.json`，只查新增 IP。

## 测活流程

两段式，兼顾速度与流量：

1. **连通性检测**：`--prescan` TCP 预检 + `--check-preset global` 多端点验证，不测速
2. **全量测速**：对所有存活节点做 10 秒窗口测速，通过者按延迟排序输出

支持协议：vless / vmess / trojan / ss / ssr / hysteria / hysteria2 / tuic

## 手动触发

自动定时已关闭。在 GitHub **Actions** 标签页选择 `Update Nodes` → **Run workflow**。
需要恢复定时采集时，取消 workflow 中 `schedule` 两行的注释即可。
