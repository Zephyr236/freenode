"""把节点列表均分为 N 份，供 CI matrix 分片并行检测。

用法：
  python util_shard.py divide nodes.txt 4 shard_          # 输出 shard_0..3
  python util_shard.py merge out.txt shard_0 shard_1 ...  # 合并去重

均分时按行号取模，保证各片大小接近且不重不漏。
"""

import sys


def divide(src, total, prefix):
    with open(src, encoding="utf-8") as f:
        lines = [ln.strip() for ln in f if ln.strip()]
    buckets = [[] for _ in range(total)]
    for i, line in enumerate(lines):
        buckets[i % total].append(line)
    for i, bucket in enumerate(buckets):
        path = f"{prefix}{i}.txt"
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(bucket) + ("\n" if bucket else ""))
        print(f"{path}: {len(bucket)}")
    print(f"合计 {len(lines)} 条")


def merge(dst, *srcs):
    seen, out = set(), []
    for path in srcs:
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and line not in seen:
                        seen.add(line)
                        out.append(line)
        except FileNotFoundError:
            print(f"{path} 不存在，跳过")
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + ("\n" if out else ""))
    print(f"合并去重后 {len(out)} 条 -> {dst}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "divide":
        divide(sys.argv[2], int(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else "shard_")
    elif cmd == "merge":
        merge(sys.argv[2], *sys.argv[3:])
    else:
        print(f"未知命令: {cmd}")
        sys.exit(1)
