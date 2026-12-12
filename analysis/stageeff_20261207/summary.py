"""res.jsonl の def と gh を 問題×スレッド×種 で並べる。python summary.py [res.jsonl]
解けた (optimal / infeasible) はその秒、解けない (時間切れ) は TL として比べ、両方 TL なら暫定解と下界の相対差を出す。
GAP1 u の秒・根の発見法の終わり (after root heuristics)・木に入った時刻 (TRSTAT outer)・STAGEEFF の行も出す。"""
import json, math, re, sys
from collections import defaultdict
rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "res.jsonl") if l.strip()]
by = {(r["problem"], r["threads"], r["seed"], r["tag"]): r for r in rows}
SOLVED = ("optimal", "infeasible")


def info(r):
    res = r["result"]; k = r["keep"]
    g1 = next((float(m.group(1)) for l in k for m in [re.search(r"GAP1 u: LP probing.*\(([\d.]+)s\)", l)] if m), None)
    rh = next((float(m.group(1)) for l in k for m in [re.search(r"after root heuristics.*\(([\d.]+)s\)", l)] if m), None)
    ts = next((float(m.group(1)) for l in k for m in [re.search(r"TRSTAT: tree start outer ([\d.]+)", l)] if m), None)
    se = [l for l in k if "STAGEEFF" in l]
    t = res.get("time") or r["tl"]
    solved = res.get("status") in SOLVED
    return dict(t=t if solved else r["tl"], solved=solved, obj=res.get("objective"), bd=res.get("bound"), g1=g1, rh=rh, ts=ts, se=se, st=res.get("status"))


def f(v, d=1):
    return "-" if v is None else f"{v:.{d}f}"


lr = defaultdict(list)
for (p, th, s, tag), r in sorted(by.items()):
    if tag != "def" or (p, th, s, "gh") not in by:
        continue
    a, b = info(r), info(by[(p, th, s, "gh")])
    ratio = b["t"] / a["t"]
    lr[th].append(math.log(ratio)); lr["all"].append(math.log(ratio))
    print(f"{p:22s} t{th} s{s}  def {a['st'][:4]:4s} {f(a['t']):>6s} (根発見 {f(a['rh']):>6s} GAP1 {f(a['g1']):>5s} 木 {f(a['ts']):>6s} 解 {a['obj']}, 界 {a['bd']})"
          f" | gh {b['st'][:4]:4s} {f(b['t']):>6s} (根発見 {f(b['rh']):>6s} GAP1 {f(b['g1']):>5s} 木 {f(b['ts']):>6s} 解 {b['obj']}, 界 {b['bd']})  比 {ratio:.3f}")
    for l in b["se"]:
        print("      ", l[:200])
for k, v in lr.items():
    print(f"幾何平均の比 {k}: {math.exp(sum(v) / len(v)):.3f} (n={len(v)})")
