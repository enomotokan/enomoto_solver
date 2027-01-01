"""C の表: python3 ctab.py (csol・csearch2・cref2.jsonl (測り直し))"""
import json
from pathlib import Path
from tab import grp
D = Path(__file__).resolve().parent; rd = lambda f: {r["problem"]: r for r in map(json.loads, open(D / f))}; so = json.load(open(D.parent / "rel240g_20261228/solu.json")); A, B, C = rd("csol.jsonl"), rd("csearch2.jsonl"), rd("cref2.jsonl"); W = []; V = []
for p, a in A.items():
    b, c = B.get(p, {}), C.get(p, {}); z = a.get("obj"); v = so[p]["value"]; s = b.get("start"); t = z
    if z is None: print(f"{p:28s} 出発の解なし"); continue
    neg = s is not None and abs(s + z) < abs(s - z)      # 最大化は目的の符号が逆
    f = lambda x: None if x is None else -x if neg else x
    e = b.get("best"); e = f(e); imp = lambda x: None if x is None else abs(z - v) - abs(x - v) > 1e-4 * max(1, abs(z)); wb, wc = imp(e), imp(c.get("obj")); ok = (b.get("vio") or 0) <= 1e-6
    if wb and ok: W.append((p, grp(p)))
    if wc: V.append((p, grp(p)))
    print(f"{p:28s} {grp(p):3s} 出発 {z:.8g} 最適 {v:.8g} | 構造 {e if e is None else format(e, '.8g')} {'良' if wb else ''} ({b.get('t')} 秒で、手 {b.get('trials')}、1 手 {round(1000*b['wall']/max(1,b['trials']),1) if b.get('trials') is not None else '—'} ms、中の初回 {b.get('tinner')} 秒、外 {b.get('outer')}、内側を解いた値 {b.get('inner')}、違反 {b.get('vio')}) | 前処理なしの既定 1T 60 秒 {c.get('obj') if c.get('obj') is None else format(c['obj'], '.8g')} {'良' if wc else ''} {c.get('status')} {b.get('err', '')[-120:]}")
print("構造で良くした", len(W), W); print("参考: 既定で良くした", len(V), V)
