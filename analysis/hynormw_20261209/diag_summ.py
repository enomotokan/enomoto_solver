"""diag.py の結果のまとめ: python analysis/hynormw_20261209/diag_summ.py <名前>
問題ごとに、設定ごとの結果・HYDIAG の割合と、def との分枝の列の並びの一致 (最初に食い違うまでの分枝の数、始めの 100・500 個の分枝で
同じ位置の列が同じ割合) を出す。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for l in (D / f"diag_{sys.argv[1]}.jsonl").read_text().splitlines() if l.strip()]
by = {}
for r in rows:
    by.setdefault((r["problem"], r["seed"]), {})[r["cfg"]] = r


def cols(r):
    out = []
    for t in r["trace"]:
        if "branch" in t:
            out.append(t[t.index("branch") + 1])
    return out


def hd(r):
    if not r["hydiag"]:
        return {}
    kv = dict(x.split("=") for x in r["hydiag"][-1].split()[1:] if "=" in x)
    n = max(int(kv["calls"]), 1)
    return {"calls": n, "floor": int(kv["floor_binding"]) / n, "psa0": int(kv["psa_zero"]) / n, "both0": int(kv["both_zero"]) / n,
            "one0": int(kv["one_zero"]) / n, "unobs": int(kv["unobs"]) / n, "unobs_ps0": int(kv["unobs_ps0"]) / n,
            "other": float(kv["other_share"]), "ps0": int(kv["ps0"]) / n}


for (p, s), m in sorted(by.items()):
    print(f"== {p} seed {s}")
    base = cols(m["def"]) if "def" in m else []
    for c, r in m.items():
        h = hd(r)
        cs = cols(r)
        first = next((i for i, (a, b) in enumerate(zip(base, cs)) if a != b), min(len(base), len(cs)))
        agr = lambda k: sum(a == b for a, b in zip(base[:k], cs[:k])) / max(min(k, len(base), len(cs)), 1)  # noqa: E731
        hs = " ".join(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}" for k, v in h.items())
        print(f"  {c:6s} {r['status']:>10s} t={r['time'] or 0:7.1f} nodes={r['nodes']} br={len(cs)} first_diff={first} agr100={agr(100):.2f} agr500={agr(500):.2f}  {hs}")
