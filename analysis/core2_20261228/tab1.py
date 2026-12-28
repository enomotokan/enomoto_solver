"""段 1 の表: python tab1.py run1.jsonl
問題ごとに、当方と CP-SAT の解・下界・秒、解の側の差と下界の側の差、CP-SAT の下界を上げた部品 (上げ幅の割合と回数) を並べる。
上げ幅は「最初に出た下界から最後まで」に対する割合 (最初の値は前処理・根の手前の境界なので分けて出す)。目的は最小化に揃えた値で比べる。"""
import collections, json, sys
R = {}
for r in map(json.loads, open(sys.argv[1])):
    R.setdefault(r["problem"], {})[r["solver"]] = r["result"]
f = lambda v: "-" if v is None else f"{v:.7g}"
for p, d in R.items():
    o, c = d.get("ours", {}), d.get("cpsat", {})
    print(f"## {p}\n  当方   {o.get('status')} 解 {f(o.get('objective'))} 下界 {f(o.get('bound'))} {f(o.get('time'))}s 節 {o.get('nodes')}")
    print(f"  CP-SAT {c.get('status')} 解 {f(c.get('objective'))} 下界 {f(c.get('bound'))} {f(c.get('time'))}s")
    B = c.get("bounds") or []; ups = collections.Counter(); n = collections.Counter(); last = first = None
    num = lambda s: float(s) if s and s not in ("inf", "-inf") else None
    # 最小化か最大化か: 動いた側で決める (#Bound の next は「まだありうる目的の範囲」)
    lo = [num(b[1]) for b in B]; up = [num(b[2]) for b in B]
    mx = c.get("objective") is not None and c.get("bound") is not None and c["bound"] > c["objective"]
    v = [(-u if u is not None else None) if mx else l for l, u in zip(lo, up)]
    for (t, _, _, who), x in zip(B, v):
        if x is None: continue
        if last is None: first = (t, x, who)
        elif x > last: ups[who.split("[")[0]] += x - last; n[who.split("[")[0]] += 1
        last = x if last is None else max(x, last)
    if first:
        tot = sum(ups.values()) or 1.0; s = -1 if mx else 1
        print(f"  CP-SAT の下界: 始め {s * first[1]:.7g} ({first[2]} {first[0]:.1f}s) → {s * last:.7g} ({B[-1][0]:.1f}s) | " + ", ".join(f"{k} {100 * a / tot:.0f}% ({n[k]} 回)" for k, a in ups.most_common(6)))
