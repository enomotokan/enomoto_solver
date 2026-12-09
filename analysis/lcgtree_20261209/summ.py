"""res_<名前>.jsonl の集計: python analysis/lcgtree_20261209/summ.py <名前> [基準の設定 (既定 def)]
- 設定ごとに、基準と両方そろった (問題, 種) で、ずらし 1 秒の幾何平均の比 (解けない回は上限で数える) と 95% 区間、解けた数、
  食い違い (両方 optimal で目的値が違う、片方 optimal で片方 infeasible)、ノード数の比 (両方 optimal の幾何平均)。
- QREPRUNE: 刈ったノード (自分・共有)・当て直しの回数・手間・省いた手間の和、刈った問題。LCGACT: 活動度を置いた回数の和。
- 1.25 倍超の遅れ・0.8 倍未満の速さの問題も出す。"""
import collections, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
name = sys.argv[1]; base = sys.argv[2] if len(sys.argv) > 2 else "def"
R = {}
for l in open(D / f"res_{name}.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
cfgs = sorted({c for _, c, _ in R}, key=lambda c: (c != base, c))
def t(r): return min(r["time"] or r["tl"], r["tl"]) if r["status"] == "optimal" else r["tl"]
for c in cfgs:
    keys = [(p, s) for p, cc, s in R if cc == c and (p, base, s) in R]
    lr = [math.log((t(R[(p, c, s)]) + 1) / (t(R[(p, base, s)]) + 1)) for p, s in keys]
    sol = [sum(R[(p, x, s)]["status"] == "optimal" for p, s in keys) for x in (base, c)]
    bad, nr, slow, fast = [], [], [], []
    for p, s in keys:
        a, b = R[(p, base, s)], R[(p, c, s)]
        if a["status"] == b["status"] == "optimal":
            if abs(a["obj"] - b["obj"]) > 1e-6 * max(1, abs(a["obj"])): bad.append(p)
            nr.append(math.log((b["nodes"] + 1) / (a["nodes"] + 1)))
        if {a["status"], b["status"]} == {"optimal", "infeasible"}: bad.append(p)
        x = (t(b) + 1) / (t(a) + 1)
        if x > 1.25: slow.append(f"{p} {x:.2f}")
        if x < 0.8: fast.append(f"{p} {x:.2f}")
    n = len(lr)
    if n == 0: continue
    m = sum(lr) / n; se = (sum((x - m) ** 2 for x in lr) / max(1, n - 1) / n) ** 0.5
    lt = [e for p, cc, s in R if cc == c for e in R[(p, cc, s)].get("lcgtree") or []]
    q = collections.Counter()
    for e in lt:
        for k, v in e.items():
            if k != "tid": q[k] += v
    qp = sorted({p for p, cc, s in R if cc == c and any(e.get("qr_pruned_own", 0) + e.get("qr_pruned_shared", 0) > 0 for e in R[(p, cc, s)].get("lcgtree") or [])})
    print(f"{c}: 回 {n} 比 {math.exp(m):.3f} [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}] 解けた {sol[0]} → {sol[1]} 食い違い {bad} "
          f"ノード比 {math.exp(sum(nr) / len(nr)) if nr else float('nan'):.3f}")
    if c != base:
        print(f"  遅い {slow}\n  速い {fast}")
    if q:
        print(f"  LCGTREE 和: 活動度を置いた {q['lcgact_sets']} 当て直し {q['qr_scans']} 見た {q['qr_looked']} 刈った 自分 {q['qr_pruned_own']} 共有 {q['qr_pruned_shared']} "
              f"節 {q['qr_clauses']} 待った {q['qr_waits']} 手間 {q['qr_spend_ticks']:.3g} 省いた {q['qr_saved_ticks']:.3g} 刈った問題 {qp}")
