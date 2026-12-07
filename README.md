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

## 高纯净出口

除按国家分类外，还会检测**出口 IP 纯净度**，把高纯净节点单独写入 `proxies/pure`。

判定方法参考 [xykt/IPQuality](https://github.com/xykt/IPQuality) 与
[zouchenzhen/proxy-audit](https://github.com/zouchenzhen/proxy-audit)，按成本分两层：

| 层 | 来源 | 用途 |
|---|---|---|
| 粗筛 | `ip-api.com`（批量 100 条/请求，45 次/分） | 全部 IP 的 proxy / hosting / mobile 标记 |
| 复核 | `ip2location.io` 的 `is_proxy`、`scamalytics.com` 的 Fraud Score | 只查粗筛通过的少数 IP |

评分方式与 proxy-audit 一致，取多源最大值：

```
risk = max(ip-api 代理 85, ip-api 机房 60, ASN 机房特征 55,
           ip2location 代理 80, scamalytics Fraud Score)
```

高纯净 = **非代理 ∧ 非机房 ∧ risk < 40 ∧ 不在 IPsum 黑名单**。任一复核源都查询失败时不做判定、
不写缓存，留给下一轮重试，避免误判。

```bash
# 单独运行
python purity.py result.txt proxies/pure
```

> 另接入 [IPsum](https://github.com/stamparm/ipsum) 黑名单（30+ 公开恶意
> IP 列表汇总，每日更新）：只要 IP 出现在 `levels/1.txt`，无论其它指标多干净，
> 都直接判为不纯净、不进入 `proxies/pure`。黑名单每轮现拉并用于输出前复核。
>
> **缓存有有效期**：地理位置几乎不变，可以长期缓存；但纯净度会随滥用举报、
> 名单更新、IP 重新分配而变化，所以 `purity_cache.json` 默认 **6 小时过期**，
> 过期后重新检测（`PURITY_TTL_HOURS` 环境变量可调）。
>
> 优先使用测活时探到的**真实出口 IP**（`results.jsonl`）参与检测，缺失时回退节点地址。
> 实测当前池约 6% 的出口 IP 满足高纯净（其余多为 VPS/机房出口）。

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
