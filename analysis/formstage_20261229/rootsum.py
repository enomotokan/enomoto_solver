"""根だけの数えの集計: python3 rootsum.py 出力.jsonl [比べる腕,...] [-v]  (今の腕は 0x)。-v で問題ごとの表も出す。"""
import json, math, sys
V = "-v" in sys.argv; A = [a for a in sys.argv[1:] if a != "-v"]; D = {}
for d in map(json.loads, open(A[0])): D[d["p"], d["arm"]] = d
arms = A[1].split(",") if len(A) > 1 else sorted({a for _, a in D} - {"0x"})
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else float("nan")
bad = [(k, d["st"], f"警告 {len(d.get('warn') or [])} 行") for k, d in D.items() if d["st"] in ("crash", "killed") or d.get("warn")]
print("行", len(D), "異常・警告", bad)
def cls(b, o0, o1):  # 根の LP・今・腕 → 伸びの比と良い/悪い
    g0, g1 = b[0] - o0, o1 - o0; tol = 1e-4 * max(1, abs(o0))
    r = g1 / g0 if g0 > tol else None
    if abs(o1 - b[0]) <= 1e-6 * max(1, abs(b[0])): return r, 0
    if r is None: return r, (g1 > g0 + tol) - (g1 < g0 - tol)
    return r, (r >= 1.05) - (r <= 0.95)
for a in arms:
    rows = []
    for (p, x), d in D.items():
        n = D.get((p, "0x"))
        if x != a or not n or "e" not in d or "e" not in n: continue
        w0, w1 = n["e"][1] - n["b"][1], d["e"][1] - d["b"][1]; r, c = cls(n["e"], n["b"][0], d["e"][0]); s = d.get("stages", [])
        rows.append(dict(p=p, r=r, c=c, w=w1 / max(w0, 1), w0=w0, it=(d["e"][2] - d["b"][2] + 10) / (n["e"][2] - n["b"][2] + 10), cut=(d["e"][3] + 10) / (n["e"][3] + 10), add=sum(bool(q["rounds"]) for q in s), clq=any("clique" in q["added"] for q in s), ib=any("implbd" in q["added"] for q in s), n=n, d=d,
            sw=sum(q["work"] for q in s) / max(w1, 1), tot=d["e"][1] / n["e"][1]))
    print(f"\n### 腕 {a}: 根のカットまで届いた {len(rows)} 問、段がカットを足した {sum(x['add'] > 0 for x in rows)} 問 (クリーク {sum(x['clq'] for x in rows)}、変数の上限 {sum(x['ib'] for x in rows)})")
    for nm, q in (("全部", rows), ("足した問題", [x for x in rows if x["add"]]), ("クリークを足した", [x for x in rows if x["clq"]]), ("変数の上限を足した", [x for x in rows if x["ib"]])):
        f = [x for x in q if x["r"] is not None]
        print(f"| {nm} | {len(q)} | 下界 良い {sum(x['c'] > 0 for x in q)} / 悪い {sum(x['c'] < 0 for x in q)} | 手間の比 {gm([x['w'] for x in q]):.3f} (軽い {sum(x['w'] <= .95 for x in q)} / 重い {sum(x['w'] >= 1.05 for x in q)}) | 求解の始めからの手間の比 {gm([x['tot'] for x in q]):.3f} | 反復の比 {gm([x['it'] for x in q]):.3f} | カットの行の比 {gm([x['cut'] for x in q]):.3f} |")
    if V:
        print("\n| 問題 | 根の LP | 今の終わり | 段の後 | 終わり | 伸びの比 | 手間の比 | 今の手間 | 反復 今→腕 | カットの行 今→腕 | 周 今→腕 | 前の段 |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
        for x in sorted(rows, key=lambda x: x["w"]):
            if not x["add"]: continue
            n, d = x["n"], x["d"]; s = d["stages"][0]
            print(f"| {x['p']} | {n['b'][0]:.7g} | {n['e'][0]:.7g} | {s['o1']:.7g} | {d['e'][0]:.7g} | {'-' if x['r'] is None else format(x['r'], '.3f')}{' ○' if x['c'] > 0 else ' ×' if x['c'] < 0 else ''} | {x['w']:.2f} | {x['w0'] / 1e9:.2f} | {n['e'][2] - n['b'][2]}→{d['e'][2] - d['b'][2]} | {n['e'][3]}→{d['e'][3]} | {sum(l[1] for l in n.get('loops', []))}→{'+'.join(str(l[1]) for l in d.get('loops', []))} | {s['rounds']} 周 [{s['added']}] {s['why']} |")
