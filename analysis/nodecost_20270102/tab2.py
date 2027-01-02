"""段 2 の表: 問題ごとに種の平均の 1 節の µs と段の割合、HiGHS の 1 節の秒 (木の間だけ)。python3 tab2.py <結果.jsonl> <HiGHS の結果.jsonl> [nc|nc4]"""
import collections as C, json, re, sys
from parts import load, G
O, H, A = sys.argv[1], sys.argv[2], (sys.argv[3:] or ["nc"])[0]
def sec(x): return float(x.rstrip("s"))
def hi(p, d):
    R = []
    for l in open(f"{H}.log/{p}.hi.s1.txt"):
        m = re.match(r"^ ?[A-Z]?\s+(\d+)\s+(\d+)\s+(\d+)\s+[\d.]+%.*\s([\d.]+)s\s*$", l)
        if m: R.append((int(m[1]), float(m[4])))
    z = [t for n, t in R if n == 0]; e = R[-1] if R else None
    return 1e6*(d["time"]-max(z))/d["nodes"] if z and d["nodes"] else None
HD = {d["p"]: d for d in map(json.loads, open(H))}
GR = [("節の LP", ["節の LP"]), ("双対証明", ["伝播: 双対証明"]), ("衝突の節", ["伝播: 衝突の節"]), ("元の行", ["伝播: 元の行・目的"]), ("カットの伝播", ["伝播: カットの溜め"]), ("解析・学び", ["衝突解析と学び"]), ("分離と後の LP", ["分離", "カットの後の解き直しの LP"]), ("強分枝", ["強分枝"]), ("大近傍・役", ["解探し: 大近傍", "解探し: 4T の役 (大近傍・改善)"]), ("他の解探し", ["解探し: 毎節の丸め", "解探し: 時分け・局所", "解探し: 潜り"]), ("LCG", ["LCG"]), ("待ち行列・復元", ["待ち行列と復元"]), ("待ち・錠", ["4T: 待ち", "4T: 錠・分け合い"])]
P = C.defaultdict(list)
for d in map(json.loads, open(O)):
    if d["arm"] != A: continue
    t, th, c, lp = load(f"{O}.log/{d['p']}.{A}.s{d['seed']}.txt"); n = d["nodes"] or 1
    S = C.defaultdict(float); N = C.defaultdict(float)
    for k, v in t.items(): S[G.get(k, k)] += sum(v)/1e9; N[G.get(k, k)] += v[1]/1e9
    tree = sum(S.values()) - S["根・再スタート"] - S["終わり"]; wall = sum(x for x, _ in th)
    P[d["p"]].append((n, 1e6*tree/n, [100*sum(S[g] for g in gs)/tree for _, gs in GR], 100*sum(N.values())/tree, 100*sum(S.values())/wall))
print("| 問題 | 節 (種 1・2) | 1 節 µs | HiGHS 1 節 µs |", " | ".join(g for g, _ in GR), "| ほか | 結果なし計 | 区間の和/壁 |\n|" + "---|"*(7+len(GR)))
for p, v in P.items():
    m = lambda f: sum(map(f, v))/len(v); h = hi(p, HD[p]); g = [m(lambda x: x[2][i]) for i in range(len(GR))]
    print(f"| {p} | {' / '.join(str(x[0]) for x in v)} | {m(lambda x: x[1]):.0f} | {'-' if h is None else f'{h:.0f}'} |", " | ".join(f"{x:.1f}" for x in g), f"| {100-sum(g):.1f} | {m(lambda x: x[3]):.0f} | {min(x[4] for x in v):.1f} |")
k = len(P); al = [[sum(x[2][i] for x in v)/len(v) for i in range(len(GR))] for v in P.values()]
print("| 平均 | | | |", " | ".join(f"{sum(a[i] for a in al)/k:.1f}" for i in range(len(GR))), "| | | |")
