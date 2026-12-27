"""scan.py の結果のまとめ。python3 scan_sum.py <結果.jsonl>: 静的にする候補のある問題ごとに、既定と ORBDIR の固定の数"""
import json, re, sys
D = [json.loads(l) for l in open(sys.argv[1])]
has = lambda d, s: any(s in x for x in d["lines"])
print("本", len(D), "| 終わり方", {e: sum(d["end"] == e for d in D) for e in {d["end"] for d in D}})
for n, s in (("オービトープあり", "full orbitopes"), ("PPLEX", "PPLEX:"), ("静的の候補 (ORBPP cond)", "ORBPP cond"), ("ORBDIR で順を変えた", "ORBDIR: REPROBE"), ("採った", ": taken")):
    L = [d["p"] for d in D if has(d, s)]; print(n, len(L), " ".join(sorted(L)))
for d in sorted(D, key=lambda d: d["p"]):
    c = [x for x in d["lines"] if "ORBPP cond" in x]; o = [x for x in d["lines"] if "ORBDIR: REPROBE" in x]
    for k, x in enumerate(c):
        m = re.search(r"cond: (\d+) orbitopes, static fixed (\d+), REPROBE fixed (\d+).*new (\d+) -> (.*) \(", x)
        t = re.search(r"REPROBE fixed (\d+).*new (\d+), free integers (\d+) -> (\d+): (.*) \((.*)s\)", o[k]) if k < len(o) else None
        print(f"{d['p']:32s} {m[1]} 個 静的 {m[2]} 固定 {m[3]} 新 {m[4]} {m[5]:20s}", f"| ORBDIR 固定 {t[1]} 新 {t[2]} 自由 {t[3]}→{t[4]} {t[5]} {t[6]}s" if t else "| 順は同じ")
