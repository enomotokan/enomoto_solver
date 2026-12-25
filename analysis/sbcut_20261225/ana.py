"""res.jsonl の集計。python3 ana.py [inc|ub]
割合 = (その腕の根の下界 − 始めの下界) ÷ (HiGHS の下界 − 始めの下界)。HiGHS は boundgap_20261224 の 1T・300 秒 (根 = 木に入って最初の行、終 = 最後)。
「手間 W」は Rc (既定の根のカットのループの手間) の倍数。1 手が大きいと上限 4 を越えるので、4 をそろえの目安にして越えた分も書く。"""
import json, sys, math
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent; sys.path.insert(0, str(D.parent / "boundgap_20261224"))
import decomp
U = sys.argv[1] if len(sys.argv) > 1 else "inc"
R = defaultdict(dict)
for r in map(json.loads, open(D / "res.jsonl")): R[r["problem"]][r["arm"], r["ub"]] = r
def highs(p):
    f = D.parent / f"boundgap_20261224/logs/m_{p}_highs.log.gz"
    if not f.exists(): f = D.parent / f"stuck240_20261207/logs/{p}_highs_t1.log.gz"
    try: ev, ts, _, h = decomp.curve_highs(f)
    except Exception as e: return None, None, repr(e)[:40]
    v = [(t, b, s) for t, b, s, _ in ev if b is not None]
    if not v: return None, None, "値なし"
    root = [b for t, b, s in v if ts is None or t <= ts]
    return (max(root) if root else None), max(b for _, b, _ in v), None
def last(r, W=1e9):
    s = [x for x in r["steps"] if "work" in x and x["work"] <= W]
    return max([x["z1"] for x in s] + [r["start"]["z"]]) if r["start"] else None
f = lambda v: "-" if v is None or not math.isfinite(v) else f"{v:.8g}"
win = defaultdict(list); rule = []
print(f"打ち切り値 {U}"); print("| 問題 | 始め | a | b | c | 木 t | HiGHS 根 | HiGHS 終 | 最適 | 割合 (対 HiGHS 終) a/b/c/t | W a/b/c/t | c の回 | 強分枝の手間 c | 締まり c (整/連/固定) | 終わり a/b/c |")
for p, q in R.items():
    g = {a: q.get((a, "inc" if a in "at" else U)) for a in "abct"}
    if any(g[a] is None or not g[a]["start"] for a in "abc"): print("|", p, "| 未完", {a: bool(g[a]) for a in g}); continue
    z0 = min(g[a]["start"]["z"] for a in "abc"); sg = g["a"]["start"]["sense"]; hr, hl, err = highs(p)
    hr, hl = (None if x is None else sg * x if sg < 0 else x for x in (hr, hl))
    Z = {a: last(g[a]) for a in "abc"}; tr = [x for x in (g["t"] or {}).get("tree", [])]
    Z["t"] = max([x[1] for x in tr] + [z0]) if tr else None
    ref = hl if hl is not None else None; den = (ref - z0) if ref is not None else 0
    fr = {a: (Z[a] - z0) / den if Z[a] is not None and den > 1e-9 * max(1, abs(z0)) else None for a in "abct"}
    w = {a: max([x["work"] for x in g[a]["steps"] if "work" in x] + [0]) for a in "abc"}; w["t"] = tr[-1][0] if tr else 0
    cs = [x for x in g["c"]["steps"] if "work" in x]; tt = cs[-1]["tight"] if cs else None
    e = {a: (g[a]["end"] or "時間")[:12] for a in "abc"}
    # c と a の差を、残りの隙間 (最適 − 始め) で割る
    gap = sg * g["a"]["best"] - z0; d = (Z["c"] - Z["a"]) / gap if gap > 1e-9 else 0
    raw = [x for x in g["c"]["steps"] if "raw" in x]
    win["c" if d > 0.01 else "a" if d < -0.01 else "同"].append((p, round(d, 4)))
    # 切り替えの判断: 1 回目の強分枝の上がり ÷ 1 候補 (最良の列) の手間 と、根のカットの伸び ÷ 手間
    print("|", p, "|", " | ".join(f(x) for x in (z0, Z["a"], Z["b"], Z["c"], Z["t"], hr, hl, sg * g["a"]["best"])), "|", "/".join("-" if v is None else f"{v:.2f}" for v in fr.values()), "|", "/".join(f"{w[a]:.1f}" for a in "abct"), "|", max([x["round"] for x in cs] + [0]), "|", f"{cs[-1]['sbwork']:.2f}" if cs else "-", "|", tt, "|", "/".join(e.values()), "|", err or "", "閉じた" if raw else "")
for k, v in win.items(): print(k, len(v), v)
