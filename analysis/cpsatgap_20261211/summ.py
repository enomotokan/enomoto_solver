"""集計: python summ.py [res_s*.jsonl ...] → 標準出力 (summ.txt)。
- 主ギャップ: |z − z*| / max(|z|, |z*|) (解なし・符号が逆なら 1)。z* は analysis/combo2_20261125/s2/solu.json の既知の最適値。
- 最初の解の時刻 (秒、解なしは「-」)・最終の主ギャップ・状態 optimal (証明) を、問題ごとに種 1〜3 で並べる。
- CP-SAT の改善解を出した部品: 結果の `inc` (ログの改善解の行) から、部品ごとに (a) 改善解の数、(b) 主ギャップを縮めた量の和
  (改善の前後の主ギャップの差、最初の解は 1 からの差)、(c) 最初の解と最後の解を出した部品。種 3 回を足す。
- 部品の分け方 (名前だけで決める): FJ・LS (fj*・ls*・*violation_ls*)、LNS (*lns*・rins*・rens*。名前ごとにも出す)、
  FP (feasibility_pump)、木 LP なし (no_lp・quick_restart_no_lp・core・fixed)、木 弱い LP (default_lp・quick_restart・
  lb_relax*)、木 強い LP (max_lp・reduced_costs・pseudo_costs・lb_tree_search・probing*)、そのほか (名前のまま)。"""
import collections, glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
SOLU = json.loads((D.parent / "combo2_20261125/s2/solu.json").read_text())
files = sys.argv[1:] or sorted(glob.glob(str(D / "res_s*.jsonl")))
rows = [json.loads(l) for f in files for l in open(f) if l.strip()]


def gap(z, zs):
    if z is None or zs is None:
        return 1.0
    if z * zs < 0:
        return 1.0
    m = max(abs(z), abs(zs))
    return 0.0 if m == 0 else abs(z - zs) / m


def group(name):
    n = name.lower()
    if n.startswith(("fj", "ls")) or "violation_ls" in n:
        return "FJ・LS"
    if "lns" in n or n.startswith(("rins", "rens")):
        return "LNS"
    if "feasibility_pump" in n:
        return "FP"
    if n in ("no_lp", "quick_restart_no_lp", "core", "fixed"):
        return "木 LP なし"
    if n in ("default_lp", "quick_restart") or n.startswith("lb_relax"):
        return "木 弱い LP"
    if n in ("max_lp", "reduced_costs", "pseudo_costs", "lb_tree_search") or n.startswith("probing"):
        return "木 強い LP"
    return "そのほか:" + name


by = collections.defaultdict(dict)
for r in rows:
    by[r["problem"]][(r["solver"], r["seed"])] = r["result"]
print(f"行 {len(rows)}、問題 {len(by)}")
st = collections.Counter((r["solver"], r["result"].get("status")) for r in rows)
print("状態:", dict(sorted(st.items())))
viol = [(r["problem"], r["seed"], r["result"].get("viol")) for r in rows if r["solver"] == "cpsat" and (r["result"].get("viol") or 0) > 1e-6]
print("CP-SAT の解で元の問題の破れ > 1e-6:", viol or "なし")
bad = []
for r in rows:
    res = r["result"]; zs = SOLU.get(r["problem"], {}).get("value")
    if res.get("status") == "optimal" and gap(res.get("objective"), zs) > 1e-6:
        bad.append((r["problem"], r["solver"], r["seed"], res.get("objective"), zs))
    if res.get("status") == "infeasible":
        bad.append((r["problem"], r["solver"], r["seed"], "infeasible", zs))
print("食い違い (optimal なのに既知の値と違う・infeasible):", bad or "なし")
print()
G = collections.Counter(); GALL = collections.Counter()
for p in sorted(by):
    zs = SOLU.get(p, {}).get("value")
    print(f"## {p} (z* = {zs})")
    for s in ("ours", "cpsat"):
        cells = []
        for seed in (1, 2, 3):
            res = by[p].get((s, seed))
            if res is None:
                cells.append("未"); continue
            ft = res.get("first_solution_time")
            cells.append(f"{'証明' if res.get('status') == 'optimal' else res.get('status')} 初 {ft:.1f}s gap {gap(res.get('objective'), zs):.2e}" if ft is not None
                         else f"{res.get('status')} 解なし")
        print(f"  {'当方' if s == 'ours' else 'CP-SAT'}: " + " | ".join(cells))
    cnt, red, first, last = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    for seed in (1, 2, 3):
        res = by[p].get(("cpsat", seed))
        if not res or not res.get("inc"):
            continue
        g0 = 1.0
        for t, z, name in res["inc"]:
            g = gap(z, zs); cnt[name] += 1; red[name] += max(g0 - g, 0.0); g0 = g
        first[res["inc"][0][2]] += 1; last[res["inc"][-1][2]] += 1
    tot = sum(red.values()) or 1.0
    for name, v in red.items():
        G[(p, group(name))] += v / tot
    if cnt:
        print("  CP-SAT の部品 (改善解の数 / 主ギャップを縮めた割合): " + ", ".join(f"{n} {cnt[n]}/{red[n] / tot:.0%}" for n in sorted(cnt, key=lambda n: -red[n])))
        print(f"  最初の解: {dict(first)}  最後の解: {dict(last)}")
        gg = collections.Counter()
        for name in red:
            gg[group(name)] += red[name] / tot
        print("  分類ごとの割合: " + ", ".join(f"{k} {v:.0%}" for k, v in gg.most_common()))
        for k, v in gg.items():
            GALL[k] += v
    print()
print("## 分類ごとの割合の和 (問題ごとの割合を足したもの、27 問なら和 27)")
for k, v in GALL.most_common():
    print(f"  {k}: {v:.2f}")
