"""解の良し悪しの表: 腕ごとに def と目的値 (最小化にそろえた値) が違う組を全部出す。どの解探しが予算で止まったかも。python3 sum_obj.py 結果.jsonl"""
import gzip, json, re, sys
D = {}
for l in open(sys.argv[1]):
    d = json.loads(l); D.setdefault((d["problem"], d["seed"]), {})[d["tag"]] = d["result"]
arms = sorted({t for v in D.values() for t in v} - {"def"})
for a in arms:
    W, B, S, M = [], [], 0, 0
    for (p, s), v in sorted(D.items()):
        if a not in v or "def" not in v: continue
        o, n = v["def"].get("objective"), v[a].get("objective")
        lg = gzip.open(f"logs/{a}_{p}_s{s}.log.gz", "rt").read()
        st = sorted(set(re.findall(r"root heuristic (.*?): stopped at its budget", lg))); M += bool(st)
        if o is None and n is None or (o is not None and n is not None and abs(o - n) <= 1e-6 * max(1, abs(o))): S += 1; continue
        r = 1e9 if n is None else -1e9 if o is None else (n - o) / max(abs(o), abs(n), 1e-9)
        (W if r > 0 else B).append((r, p, s, o, n, v["def"].get("status"), v[a].get("status"), st))
    print(f"## {a}: 組 {S+len(W)+len(B)}、止まった組 {M}、同じ {S}、悪化 {len(W)}、改善 {len(B)}")
    for name, X in (("悪化", sorted(W, reverse=True)), ("改善", sorted(B))):
        for r, p, s, o, n, so, sn, st in X:
            rr = "解なしに" if r == 1e9 else "解なしから" if r == -1e9 else f"{100*r:+.1f}%"
            print(f"| {name} | {p} s{s} | {o if o is None else format(o, '.6g')} | {n if n is None else format(n, '.6g')} | {rr} | {', '.join(st) or '(止まっていない)'} |")
