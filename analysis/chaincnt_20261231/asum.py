"""A の表: python3 asum.py"""
import json, os
D = os.path.dirname(os.path.abspath(__file__)); K = json.load(open(D + "/pick.json")); chk = set(K["chk_tour"] + K["chk_clq"]); S = json.load(open(D + "/../rel240g_20261228/solu.json"))
print("| 問題 | 終わり | 終わりの秒 | 最後の解の秒 | 解の差 | 下界の差 | 解待ち |\n|---|---|---|---|---|---|---|")
w = []
for r in sorted(map(json.loads, open(D + "/a.jsonl")), key=lambda r: r["p"]):
    s = (S.get(r["p"]) or {}).get("value"); g = lambda v: None if v is None or s is None else abs(v - s) / max(abs(s), 1e-9 if s else 1)
    G, B = g(r.get("obj")), g(r.get("bound")); lim = r["status"] == "time_limit"
    # 解の差 1% 以上か解なし (時間切れ)、または解けて最後の解が終わりの半分以上
    y = (lim and (r.get("obj") is None or (G or 0) >= .01)) or (not lim and r.get("last") is not None and r["last"] >= .5 * r["time"])
    y = y or (lim and r.get("last") is not None and r["last"] >= .5 * r["time"]); w += [r["p"]] if y else []
    f = lambda v: "-" if v is None else f"{v:.2%}"
    print(f"| {r['p']}{' (確)' if r['p'] in chk else ''} | {r['status']} | {r['time']:.0f} | {'-' if r.get('last') is None else '%.0f' % r['last']} | {'解なし' if r.get('obj') is None else f(G)} | {f(B)} | {'長い' if y else ''} |")
print("\n解待ちが長い:", len(w), *w)
