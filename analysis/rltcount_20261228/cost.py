"""段 5 (検出 + 分離の手間の割合) と、効いた問題の今の実力 (rel240g_20261228 の 4T・600 秒・並べ替えなし) を並べる。引数なし。
手間は serial/ (直列) があればそれ、なければ sep/ (3 並列、長めに出る)。分母は 600 秒、解けた問題は 4T で解く時間。"""
import json, statistics as st
from pathlib import Path
import sep
D = sep.D; R = {}
for f in sorted((D.parent / "rel240g_20261228").glob("res_*.jsonl"), key=lambda f: ("fix" in f.name, f.name)):
    if "try" in f.name or "vdiff" in f.name: continue
    for l in f.read_text().splitlines():
        r = json.loads(l)
        if r.get("perm") == 0 and r.get("seed") == 1 and r.get("th") == 4: R[r["problem"], r["solver"]] = r
sh = []; lp = []
for n in sep.P["all"]:
    f = D / "serial" / f"{n}.txt"
    if not f.exists(): f = D / "sep" / f"{n}.txt"
    if not f.exists(): continue
    r = sep.read(f)
    if not r["end"] or not sum(r["sep"][0]["n"]): continue
    o = R.get((n, "ours")); den = o["time"] if o and o["status"] in ("optimal", "infeasible") else 600
    sh.append((100 * (r["det"] + r["end"][3]) / den, n)); lp.append((100 * (r["det"] + r["end"][3] + r["end"][4]) / den, n))
for k, v in (("検出 + 分離", sh), ("検出 + 分離 + LP の解き直し", lp)):
    v.sort(); print(f"{k}: {len(v)} 問、中央値 {st.median(x for x, _ in v):.3f}%、5% を越える {sum(x > 5 for x, _ in v)} 問:", ", ".join(f"{n} {x:.0f}%" for x, n in v[::-1] if x > 5))
print("記録のない問題:", [n for _, n in sh if (n, "ours") not in R])
for n in "neos-4300652-rahue map10 neos8 neos-4722843-widden neos-3754480-nidda cvs16r128-89 reblock115 uct-subprob radiationm40-10-02 unitcal_7 map16715-04".split():
    a = sep.read(D / "sep" / f"{n}.txt")["end"]
    print(n, f"根 {a[0]:.8g} RLT {a[1]:.8g} 最適 {sep.S.get(n)}", *(f"| {s} {q['status']} {q['time']:.1f}s 下界 {q['bound']} ノード {q['nodes']}" for s in ("ours", "highs", "copt", "gurobi", "scip") if (q := R.get((n, s)))))
