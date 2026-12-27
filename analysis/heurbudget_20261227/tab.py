"""scan.py の結果から、予算に対し手間・CPU 秒が 1.5 倍を越える解探しの表。python3 tab.py 結果.jsonl [倍 1.5] [下限の秒 0.5]
予算は RHBUD が rootcap_left (1 本の上限と全体の残りの小さい方。残り時間より大きいときは残り時間まで)、RHSUB がサブ MIP の手間の期限。"""
import json, sys, re
from collections import Counter, defaultdict
F = float(sys.argv[2]) if len(sys.argv) > 2 else 1.5; MIN = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
opt = lambda s: None if s == "None" else float(s[5:-1]); n = Counter(); T = []; S = []; big = defaultdict(list); st = Counter(); conv = defaultdict(list)
for l in open(sys.argv[1]):
    d = json.loads(l); st[d["result"]["status"]] += 1
    if any("ROOTCAP h: root" in r for r in d["rows"]): n["予算のある問題"] += 1
    for r in d["rows"]:
        c = r.split("\t")
        if c[0] == "RHBUD":
            b, tk, cpu, w = opt(c[2]), *map(float, c[4:7]); n["RHBUD"] += 1
            if cpu > 0.5: conv[c[1]].append(cpu / max(tk, 1e-9))
            if b is None: n["予算なし"] += 1; continue
            if max(tk, cpu) > F * b and cpu > MIN: T.append((cpu / max(b, 1e-3), d["problem"], c[1], b, tk, cpu, w, c[7]))
        elif c[0] == "RHSUB":
            b, tk, cpu = opt(c[2]), float(c[3]), float(c[4]); n["RHSUB"] += 1
            if b is not None and max(tk, cpu) > F * b and cpu > MIN: S.append((cpu / b, d["problem"], c[1], b, tk, cpu, c[6], c[7]))
print(dict(st), dict(n))
print("## 解探し 1 本 (倍, 問題, 名前, 予算, 手間の秒, CPU 秒, 秒, 期限を掛けたか)", len(T))
for t in sorted(T, key=lambda t: -t[5]): print(f"{t[0]:7.1f} {t[1]:28} {t[2]:26} {t[3]:7.2f} {t[4]:7.2f} {t[5]:7.2f} {t[6]:7.2f} {t[7]}")
print("## サブ MIP", len(S))
for t in sorted(S, key=lambda t: -t[5]): print(f"{t[0]:7.1f} {t[1]:28} {t[2]:26} {t[3]:7.2f} {t[4]:7.2f} {t[5]:7.2f} n{t[6]} {t[7]}")
print("## CPU 秒 / 手間の秒 (CPU 0.5 秒を越えた回の中央値・最大・数)")
for k, v in sorted(conv.items(), key=lambda t: -len(t[1])): v.sort(); print(f"  {k:28} {v[len(v)//2]:6.2f} {v[-1]:8.2f} {len(v)}")
