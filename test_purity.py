"""purity.py 的离线单元测试（不联网，深检函数被替换为桩）"""
import unittest
import purity


def rec(**kw):
    base = {"status": "success", "query": "1.2.3.4", "proxy": False,
            "hosting": False, "mobile": False, "isp": "", "as": "",
            "countryCode": "US"}
    base.update(kw)
    return base


class TestPurity(unittest.TestCase):
    def test_hosting_keyword(self):
        self.assertTrue(purity._looks_like_hosting("DigitalOcean, LLC", "AS14061"))
        self.assertFalse(purity._looks_like_hosting("China Telecom", "AS4134"))

    def test_coarse_proxy(self):
        r = purity.check_ip("1.2.3.4", rec(proxy=True, hosting=True), deep=False)
        self.assertFalse(r["pure"])
        self.assertEqual(r["risk"], 85)
        self.assertEqual(r["type"], "datacenter")

    def test_coarse_clean(self):
        r = purity.check_ip("1.2.3.4", rec(isp="China Telecom", **{"as": "AS4134"}), deep=False)
        self.assertEqual(r["risk"], 0)
        self.assertTrue(r["pure"])
        self.assertTrue(r["confirmed"])

    def test_deep_flagged(self):
        purity._ip2location = lambda ip: True
        purity._scamalytics = lambda ip: 0
        r = purity.check_ip("1.2.3.4", rec(), deep=True)
        self.assertFalse(r["pure"])
        self.assertEqual(r["risk"], 80)
        self.assertEqual(r["type"], "proxy")

    def test_deep_both_failed(self):
        # 两个深检源都失败：不能判纯净，且标记未确认
        purity._ip2location = lambda ip: None
        purity._scamalytics = lambda ip: None
        r = purity.check_ip("1.2.3.4", rec(), deep=True)
        self.assertFalse(r["pure"])
        self.assertFalse(r["confirmed"])

    def test_deep_one_ok(self):
        purity._ip2location = lambda ip: False
        purity._scamalytics = lambda ip: 10
        r = purity.check_ip("1.2.3.4", rec(), deep=True)
        self.assertTrue(r["pure"])
        self.assertTrue(r["confirmed"])
        self.assertEqual(r["risk"], 10)

    def test_ipsum_blacklist(self):
        bl = {"1.2.3.4"}
        r = purity.check_ip("1.2.3.4", rec(isp="China Telecom", **{"as": "AS4134"}),
                            deep=False, blacklist=bl)
        self.assertFalse(r["pure"])
        self.assertGreaterEqual(r["risk"], 90)
        self.assertIn("ipsum:blacklist", r["reasons"])

        r2 = purity.check_ip("5.6.7.8", rec(isp="China Telecom", **{"as": "AS4134"}),
                             deep=False, blacklist=bl)
        self.assertTrue(r2["pure"])
        self.assertNotIn("ipsum:blacklist", r2["reasons"])

    def test_mobile(self):
        r = purity.check_ip("1.2.3.4", rec(mobile=True), deep=False)
        self.assertEqual(r["type"], "mobile")

    def test_cache_ttl(self):
        import time
        now = time.time()
        fresh = {"pure": True, "checked_at": int(now - 60)}
        stale = {"pure": True, "checked_at": int(now - purity.PURITY_TTL_HOURS * 3600 - 60)}
        legacy = {"pure": True}  # 无时间戳
        self.assertTrue(purity._is_fresh(fresh, now))
        self.assertFalse(purity._is_fresh(stale, now))
        self.assertFalse(purity._is_fresh(legacy, now))

    def test_load_real_ips_formats(self):
        import json, tempfile, os
        p1 = tempfile.mktemp()
        with open(p1, "w") as f:
            json.dump({"vless://a@1.1.1.1:1#a": "8.8.8.8"}, f)
        self.assertEqual(purity.load_real_ips(p1), {"vless://a@1.1.1.1:1#a": "8.8.8.8"})
        # 单行 jsonl 不应被误判为扁平映射
        p2 = tempfile.mktemp()
        with open(p2, "w") as f:
            f.write('{"link":"vless://a@1.1.1.1:1#a","ip":"8.8.8.8"}\n')
        self.assertEqual(purity.load_real_ips(p2), {"vless://a@1.1.1.1:1#a": "8.8.8.8"})
        # 多行 jsonl
        p3 = tempfile.mktemp()
        with open(p3, "w") as f:
            f.write('{"link":"vless://a@1.1.1.1:1#a","ip":"8.8.8.8"}\n'
                    '{"link":"vless://b@2.2.2.2:2#b","ip":"9.9.9.9"}\n')
        self.assertEqual(len(purity.load_real_ips(p3)), 2)
        for x in (p1, p2, p3):
            os.remove(x)


if __name__ == "__main__":
    unittest.main()
