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
└── SG     # 新加坡
```

> 无法确认归属地的节点**直接丢弃**，不再输出 `ZZ`：
> 这类节点连 5 个不同的 IP 查询站都访问不了，实际可用性极差。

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
> 只有这些站点全部失败的节点才会被丢弃——它们连 5 个不同的 IP 查询站
> 都访问不了，说明兼容性极差，留在池里只会影响可用率。
>
> 归属地查询结果缓存在 `geo_cache.json`，只查新增 IP。

## 测活流程

三阶段，检测按 6 个分片并行，每个节点仍被完整测试：

| 阶段 | 内容 |
|---|---|
| collect | 抓取 60+ 源的节点，去重后均分为 6 份 |
| check ×6 | 每份独立做「`--prescan` TCP 预检 → 多端点连通验证 → 全量测速」 |
| merge | 合并分片结果 → 补测缺失出口 IP → 按国家分类 → 提交 |

节点不重不漏：按行号取模分片，merge 阶段再次去重。

支持协议：vless / vmess / trojan / ss / ssr / hysteria / hysteria2 / tuic

## 数据源

除 60+ 个常规订阅源外，还接入了 **indiavpn.github.io**（每日更新）：

- 节点存放在 `uploads/YYYY/MM/N-YYYYMMDD.txt`，每文件是 base64 编码的节点列表
- 每天有 5 个编号批次（0–4），互不重叠，**全部抓取**
- 脚本按当天日期动态计算 URL；当天未生成时自动回退前一天（最多 3 天）
- 实测单日约 500 条，覆盖 vless / ss / vmess / trojan / anytls / socks /
  wireguard / hysteria / hysteria2 等协议

## 手动触发

自动定时已关闭。在 GitHub **Actions** 标签页选择 `Update Nodes` → **Run workflow**。
需要恢复定时采集时，取消 workflow 中 `schedule` 两行的注释即可。
