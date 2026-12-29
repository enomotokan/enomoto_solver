# rrscan.jsonl.gz の集計: (a) 固定 10% 以上で見送った問題数 (b) 実測 ÷ 見積もり (c) 見送った後の木の秒。費用 × 残る割合 にしたとき通る問題も数える。使い方: python3 rrsum.py [-v]
import gzip, json, statistics as st, sys
from collections import defaultdict
from pathlib import Path
R = [json.loads(l) for l in gzip.open(Path(__file__).parent / "rrscan.jsonl.gz")]
q = lambda v, a: sorted(v)[min(len(v) - 1, int(a * len(v)))]
for t in (1, 4):
    A = [r for r in R if r["t"] == t and r["n"] is not None and r["N"]]
    if not A: continue
    print(f"== {t}T: ログ {len({r['f'] for r in A})}、問題 {len({r['p'] for r in A})}")
    z = [r for r in A if r["k"] == 0 and not r["m"] and r["w"] > 0]
    print("  最初の根の w / C: 四分位", *(round(q([r["w"] / r["c"] for r in z], a), 2) for a in (.25, .5, .75)))
    c = defaultdict(list)
    for r in A:
        if r["r"] and not r["m"] and "c1" in r: c[r["p"]].append((r["c1"] / r["c"], r["c1"] / r["c"] / max(1 - r["s"], 1e-3)))
    if c:
        a, b = ([st.median(x[i] for x in v) for v in c.values()] for i in (0, 1))
        print(f"  (b) 実測 ÷ 見積もり ({len(c)} 問、問題ごとの中央値の分布): 四分位", *(round(q(a, x), 2) for x in (.25, .5, .75)), "最大", round(max(a), 2), "| 実測 ÷ (見積もり × 残る割合): 四分位", *(round(q(b, x), 2) for x in (.25, .5, .75)))
    for m in (False, True):
        g = defaultdict(list)
        for r in A:
            if not r["r"] and r["m"] == m and r["n"] / r["N"] >= .1: g[r["p"]].append(r)
        al = {p: len({r["f"] for r in A if r["p"] == p}) for p in g}
        ok = lambda r: r["w"] * r["s"] >= r["c"] * (1 - r["s"])
        fl = {p for p, v in g.items() if sum(map(ok, v)) * 2 >= len(v)}
        print(f"  (a) 固定 10% 以上で見送り ({'実測' if m else '見積もり'}の費用): {len(g)} 問、うち費用 × 残る割合 なら半分以上の回で通る {len(fl)} 問、木の秒の中央値 {st.median([r['tr'] for v in g.values() for r in v if 'tr' in r] or [0]):.1f}")
        if "-v" in sys.argv:
            for p, v in sorted(g.items(), key=lambda x: -st.median(r.get("tr", 0) for r in x[1])):
                tr = [r["tr"] for r in v if "tr" in r]
                print(f"    {p[:26]:26} {len({r['f'] for r in v}):3}/{al[p]:3} 走 固定 {st.median(r['n']/r['N'] for r in v):.2f} w/C {st.median(r['w']/r['c'] for r in v):5.2f} C {st.median(r['c'] for r in v):6.1f} 木 {st.median(tr) if tr else -1:6.1f} 秒 {'通る' if p in fl else ''} {'木から再 %d' % n if (n := sum(bool(r.get('rs')) for r in v)) else ''}")
