"""木の形の秒の表: python3 treesec.py 結果.txt 上限秒 (行は「TH 数」と「問題.種 | 環境変数 | JSON」)。腕は 根だけ B・K = 64・a。比は根だけに対する 10 秒ずらしの幾何平均"""
import collections, json, math, sys
TL = float(sys.argv[2]); th = 0; R = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    if l.startswith("TH"): th = int(l.split()[1]); continue
    x, a, j = l.split(" | ", 2); k = a.split("TREE=")[1].strip() if "TREE=" in a else "B"
    try: R[th, x][k] = json.loads(j)
    except ValueError: print("異常", l)
t = lambda d: min(d["time"], TL) if d["status"] == "optimal" else TL
for h in sorted({k[0] for k in R}):
    G = collections.defaultdict(list)
    for (q, x), d in R.items():
        if q != h: continue
        print(f"{h}T {x}", *[f"{k} {t(v):.1f}" + ("" if v["status"] == "optimal" else f"(下界 {v['bound']:.6g})") + f" z {v['objective']:.8g}" for k, v in d.items()])
        for k in d: k != "B" and G[k].append(math.log((t(d[k]) + 10) / (t(d["B"]) + 10)))
    print(f"{h}T 比", {k: round(math.exp(sum(v) / len(v)), 3) for k, v in G.items()})
