"""先端の測り直しの表と段の内訳: python split.py [腕=ours]  (../hloss_20261226/split.py の読み方を使う)。秒は 1 走ずつ。
判定は README の 0 節: 3 並びのうち 2 つ以上で遅く (1.5 倍・5 秒)、比の幾何平均も 1.5 以上なら「残す」。"""
import collections, gzip, importlib.util, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; s = importlib.util.spec_from_file_location("hs_split", D.parents[1] / "hloss_20261226/split.py"); H = importlib.util.module_from_spec(s); s.loader.exec_module(H)
an = sys.argv[1] if len(sys.argv) > 1 else "ours"; R = {(r["th"], r["p"], r["q"], r["who"], r.get("ro", False)): r for r in map(json.loads, open(D / "res.jsonl"))}
f = lambda x: "—" if x is None else f"{x:.1f}"; ok = lambda r: r["status"] in ("optimal", "infeasible"); t = lambda r: f"{r['time']:.1f}" if ok(r) else f">{r['time']:.0f}"
def log(th, p, q, w, v, ro=False): return gzip.open(D / f"logs/{p}__q{q}{'r' if ro else ''}_{th}t_{w}_{v}.log.gz", "rt", errors="replace").read()
_log = log; log = lambda *a, **k: re.sub(r"^\[ *[\d.]+\] ", "", _log(*a, **k), flags=re.M)  # part2 のログは行頭に秒が付く
for th in (1, 4):
    G = collections.defaultdict(list)
    for (h, p, q, w, ro), r in R.items():
        if h == th and w == an and not ro and (th, p, q, "highs", False) in R: G[p].append((q, r, R[th, p, q, "highs", False]))
    if not G: continue
    print(f"\n### {th}T\n\n| 問題 | 並び | 当方 | HiGHS | 比 | 前 | 根LP | カット | 根の解探し | 木 | (強分枝) | (ノードLP) | (LCG) | ノード | 再スタート | H 前処理 | H 根LPまで | H 根の終わり | H ノード | H 再スタート | 判定 |\n|" + "---|" * 21)
    for p, L in sorted(G.items()):
        rt = [a["time"] / b["time"] for _, a, b in L if ok(b)]; n = sum(ok(b) and a["time"] >= 1.5 * b["time"] and a["time"] - b["time"] >= 5 for _, a, b in L); g = math.exp(sum(map(math.log, rt)) / len(rt)) if rt else 0
        for i, (q, a, b) in enumerate(sorted(L, key=lambda x: x[0])):
            d = H.ours(log(th, p, q, an, a["ver"]), a["time"]); e = H.highs(log(th, p, q, "highs", "h"))
            print(f"| {p} | q{q} | {t(a)} | {t(b)} | {a['time'] / b['time']:.2f} | " + " | ".join(f(d[c]) for c in ("pre", "lp", "cut", "heur", "tree", "sb", "nlp", "lcg")) + f" | {a.get('nodes')} | {d['rs']} | " + " | ".join(f(e[c]) for c in ("pre", "lp", "root")) + f" | {b.get('nodes')} | {e['rs']} | {('残す' if n >= 2 and g >= 1.5 else '消えた') + f' ({n}/{len(L)}、{g:.2f})' if not i else ''} |")
