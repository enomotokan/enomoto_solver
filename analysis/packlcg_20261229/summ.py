"""packlcg の集計: python3 summ.py 結果.jsonl [腕 (既定 sh)] [スレッドの名前に含む文字 (下界を上げる役だけを見るとき)]。README の 2 節の線をそのまま当てる。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent; arm = sys.argv[2] if len(sys.argv) > 2 else "sh"; who = sys.argv[3] if len(sys.argv) > 3 else ""
R = defaultdict(dict)
for l in (D / sys.argv[1]).read_text().splitlines():
    r = json.loads(l); p, th, tl, s, a = r["key"]
    if a == arm: R[p][s] = r
NAME = ["clq", "vol", "l2", "dff", "sub"]; SET = {"vol+l2": (1, 2), "全部": (1, 2, 3, 4)}
f = lambda v: "—" if v is None else f"{v:.2g}" if abs(v) < 10 else f"{v:.0f}"  # noqa: E731
def agg(r):
    q = [x for x in r["pack"] if who in x["who"]]; o = {"n": len(q)}
    v = lambda k: sum(x[k] for x in q); w = lambda k: [sum(c) for c in zip(*(x[k] for x in q))] or [0] * 9  # noqa: E702,E731
    st = [sum(sum(x["st"][t]) for x in q) for t in range(5)]; sh = v("base_secs") + sum(w("secs")[:5]) + v("ana_secs") + v("cas_secs")
    o.update(sc=w("sc"), sc0=w("sc0"), st=st, T=max(v("run_secs") - sh, 1e-9), G=w("others")[1], secs=w("secs"), base=v("base_secs") + v("det_secs"), dead=w("dead_secs"), dconf=w("dead_conf"), conf=v("conf"), fix=v("fix"), touch=v("touch"), eval=w("eval"), rest=w("rest"), ex=w("ex"), fx=w("fx"), cl=w("cl"), bad=v("bad_sol"), ok=v("ok_sol"), cas=[sum(x["cas"][i] for x in q) for i in range(4)], skip=v("skip"), first0=[x["first0"] for x in q if x["first0"]], items=max((x["items"] for x in q), default=0), bins=max((x["bins"] for x in q), default=0))
    for n, S in SET.items():
        g = sum(o["sc"][t] + st[t] for t in S); t = o["base"] + sum(o["secs"][i] for i in S); dd = sum(o["dead"][i] for i in S)
        A = (g / t) / (o["G"] / o["T"]) if t and o["G"] else (float("inf") if g else 0.0); B = dd / t if t else 0.0
        o[n] = dict(g=g, t=t, A=A, B=B, ok=g > 0 and A >= 1 and B >= 1)
    return o
print("| 問題 | 種 | LCG の秒 (影を除く) / 衝突 | 固定点の節点 / 調べた | 矛盾 clq・vol・l2・dff・sub | 固定 同じ順 | 影の秒 (構造・clq・vol・l2・dff・sub) | 割合 (clq を除く) | A (vol+l2 / 全部) | B (vol+l2 / 全部) | 理由の文字 → 節の長さ・段 → 決定だけ (今の節の長さ・段) | 結果 |"); print("|" + "---|" * 12)
good = defaultdict(set); tot = [0] * 5; tots = [0] * 5; bad = ok = 0
for p in R:
    for s, r in sorted(R[p].items()):
        if not r["pack"]: print(f"| {p} | {s} | 構造なし・LCG なし ({(r['res'] or {}).get('status')} {(r['res'] or {}).get('time')}) |" + " |" * 9); continue
        o = agg(r); bad += o["bad"]; ok += o["ok"]
        for t in range(5): tot[t] += o["sc"][t]; tots[t] += o["st"][t]
        for n in SET:
            if o[n]["ok"]: good[n, s].add(p)
        e, c = o["ex"], o["cl"]; d = lambda a, b: f(a / b) if b else "—"  # noqa: E702,E731
        x = r["res"] or {}
        print(f"| {p} | {s} | {o['T']:.1f} / {o['conf']} | {o['fix']} / {o['eval'][0]} | {'・'.join(map(str, o['sc'][:5]))} (決定の前 {sum(o['sc0'][1:5])}) | {'・'.join(map(str, o['st']))} | {f(o['base'])}・{'・'.join(f(t) for t in o['secs'][:5])} | {100 * o['全部']['t'] / o['T']:.0f}% | {f(o['vol+l2']['A'])} / {f(o['全部']['A'])} | {f(o['vol+l2']['B'])} / {f(o['全部']['B'])} | {d(e[1], e[0])} → {d(e[5], e[4])}・{d(e[6], e[4])} → {d(e[7], e[4])} ({d(c[1], c[0])}・{d(c[2], c[0])}) | {x.get('status')} {f(x.get('time') or 0)}s {x.get('bound')} |")
print("\n矛盾の合計", dict(zip(NAME, tot)), "固定の合計", dict(zip(NAME, tots)), f"見張り: 影の矛盾の下・影の固定を破る良い解 {bad}、そうでない解 {ok}")
for n in SET: print(f"{n}: 種ごとの A と B を満たす問題", {s: sorted(good[k, s]) for k, s in sorted(good) if k == n}, "→ 両方の種:", sorted(good[n, 1] & good[n, 2]))
