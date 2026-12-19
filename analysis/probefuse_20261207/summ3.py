"""段 2 の合格の判定: cmp.sh の出力 (cmp3.jsonl など) から、普通のプロービングの出したもののうち LCG の側で表せないもの (取りこぼし) を
問題ごと・種類ごとに数える。LCG の境界がより強くて要らなくなったもの・LCG が実行不能を示した回は prelcg.rs の probe_compare の側で除いてある。
手間 (秒) の比べも並べる。
python3 analysis/probefuse_20261207/summ3.py [cmp3.jsonl]"""
import json, sys
f = sys.argv[1] if len(sys.argv) > 1 else "analysis/probefuse_20261207/cmp3.jsonl"
cols = ["b0", "b1", "b2", "edges", "equiv", "i0", "i1", "i2", "istep"]
names = {"b0": "0-1 の固定", "b1": "整数の締め", "b2": "連続の締め", "edges": "組", "equiv": "同値", "i0": "含意 (相手 0-1)", "i1": "含意 (相手 整数)", "i2": "含意 (相手 連続)", "istep": "(別) 連続の道筋の差"}
tot = {c: 0 for c in cols}
tsec = [0.0, 0.0]
rows = []
for l in open(f):
    x = json.loads(l)
    m = {c: 0 for c in cols}
    sec = [0.0, 0.0]
    calls = cut = 0
    for c in x["cmp"]:
        if "normal" not in c:
            continue
        calls += 1
        sec[0] += c["normal"]["secs"]
        sec[1] += c["lcg"]["secs"]
        cut += int(c["lcg"].get("cut", False))
        mm = c.get("miss")
        if mm is None:
            continue
        for i in range(3):
            m["b%d" % i] += mm["bounds"][i]
            m["i%d" % i] += mm["implied"][i]
        m["edges"] += mm["edges"]
        m["equiv"] += mm["equiv"]
        m["istep"] += mm.get("implied_step", 0)
    for c in cols:
        tot[c] += m[c]
    tsec[0] += sec[0]
    tsec[1] += sec[1]
    rows.append((x["problem"], x["status"], calls, cut, sec, m, x.get("miss_examples", [])))
print("| 問題 | 回 | 打ち切り | 普通の秒 | LCG の秒 | " + " | ".join(names[c] for c in cols) + " |")
print("|---" * (5 + len(cols)) + "|")
for p, st, calls, cut, sec, m, ex in rows:
    print("| %s | %d | %d | %.2f | %.2f | " % (p, calls, cut, sec[0], sec[1]) + " | ".join(str(m[c]) if m[c] else "" for c in cols) + " |")
print()
print("合計: 普通 %.1f 秒・LCG %.1f 秒" % tuple(tsec))
print("取りこぼし: " + "、".join("%s %d" % (names[c], tot[c]) for c in cols))
print()
print("## 取りこぼしの例 (問題ごとに最初の数個)")
for p, st, calls, cut, sec, m, ex in rows:
    if any(m.values()) and ex:
        print("- %s" % p)
        for e in ex[:6]:
            print("  - `%s`" % e)
