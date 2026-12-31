"""12.3 節 (a)(c) の集計: python3 utsum.py 出力.jsonl [札]  (縮めた割合 = (試作の下界 − 既定の下界) / (最適値 − 既定の下界)、0〜1 に切る。既定が閉じていれば、割合は試作も閉じたとき 1・閉じないとき 0)"""
import json, sys, collections
R = {(r["problem"], r["seed"], r["arm"]): r for f in sys.argv[1].split(",") for r in map(json.loads, open(f))}; a = sys.argv[2] if len(sys.argv) > 2 else "1"
C = {r["problem"]: r for r in map(json.loads, open("ser.jsonl")) if r.get("win")}; C |= {r["problem"]: r for r in map(json.loads, open("recount.jsonl")) if r["problem"] in C}
ok = lambda r: r["status"] in ("optimal", "infeasible"); clip = lambda v: min(1.0, max(0.0, v)); tol = lambda *v: 1e-4 * max(1e-2, *map(abs, v)); W = collections.Counter(); F = []; K = []
print(f"誤り {sum('WRONG' in r for r in R.values())} panic {sum(r['panic'] for r in R.values())}\n問題 種 | 既定の下界 → 試作 (最適値) | 割合 数え | 既定の解 → 試作 | 試し/当たり 秒")
for (n, s, x), r in sorted(R.items()):
    if x != a or (n, s, "off") not in R: continue
    d = R[n, s, "off"]; o = d["opt"]; zd, zr = d["objective"], r["objective"]; sg = -1 if zd is not None and d["bound"] > zd else 1   # 最小化の形
    bd, br, o1 = sg * d["bound"], sg * r["bound"], sg * o
    f = float(ok(r)) if ok(d) else 1.0 if ok(r) else clip((br - bd) / (o1 - bd)) if o1 - bd > tol(o1, bd) else 0.0; F.append(f)
    k = C[n]["close"] if n in C else None; K.append(k if k is None else clip(k))
    W["下界良" if br - bd > tol(br, bd) else "下界悪" if bd - br > tol(br, bd) else "下界同"] += 1; inf = float("inf"); zd, zr = (inf if z is None else sg * z for z in (zd, zr))
    if zd != zr: W["解良" if zr == zr and zd - zr > (tol(zd, zr) if zd < inf else 0) else "解悪" if zr - zd > (tol(zd, zr) if zr < inf else 0) else "解同"] += 1
    W["既定で解けた"] += ok(d); W["試作で解けた"] += ok(r)
    print(f"{n} {s} | {d['bound']:.7g}{'*' if ok(d) else ''} → {r['bound']:.7g}{'*' if ok(r) else ''} ({o:.7g}) | {f:.3f} {'' if k is None else round(clip(k), 3)} | {d['objective']} → {r['objective']} | {r['mark']}/{r['hits']} {r['secs']}")
print(dict(W)); print(f"割合の平均 {sum(F) / len(F):.4f}", "" if None in K else f"数えの平均 {sum(K) / len(K):.4f} 比 {sum(F) / sum(K):.3f}")
