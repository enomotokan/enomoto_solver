#!/usr/bin/env python3
"""light.jsonl の集計。(a) 普通のプロービングの発見のうち何割を先に取るか、(b) 手間の比、(c) 前処理の終わりにまだないもの"""
import json, sys
from pathlib import Path
D = [json.loads(l) for l in open(Path(__file__).with_name("light.jsonl"))]; D = list({d["p"]: d for d in D}.values()); X = ("l4", "li", "l2", "full")
print("問題 | 0-1列 | 実物 [調べた/候補 固定 締め 同値 秒] | 固定 l4/li/l2/full | 締め | 同値 | 衝突 | 手間 l4 li l2 (full の何分の 1) | 秒 l4 li l2 full | full で調べた割合 | 終わりにない l2: 固定 締め 同値 衝突 ‖ full: 同じ")
T = {k: [0] * 4 for k in ("fix", "tight", "eq", "conf", "work", "sec")}
for d in D:
    if "full" not in d: print(d["p"], d); continue
    F = d["full"]; g = lambda k: "/".join(str(d[a][k]) for a in X); r = d["real"][0] if d["real"] else None
    for k in T:
        for i, a in enumerate(X): T[k][i] += d[a][k]
    if "-a" not in sys.argv and not any(F[k] for k in ("fix", "tight", "eq")) and not any(d["l2"][k] for k in ("new_fix", "new_tight", "new_eq", "new_conf")): continue
    n = lambda a: " ".join(str(d[a][k]) for k in ("new_fix", "new_tight", "new_eq", "new_conf"))
    print(d["p"], "|", d["nbin"], "|", f'{r[0]}/{r[1]} {r[2]} {r[3]} {r[5]} {r[7]}' if r else "-", "|", g("fix"), "|", g("tight"), "|", g("eq"), "|", g("conf"), "|", " ".join(f'{F["work"]/max(1,d[a]["work"]):.0f}' for a in X[:3]), "|", " ".join(f'{d[a]["sec"]:.2f}' for a in X), "|", f'{F["probed"]/max(1,F["cand"]):.0%}', "|", n("l2"), "‖", n("full"), "" if d["haveE"] else "(表なし)", "mismatch" if "mismatch" in d["final"] else "")
print("合計 l4/li/l2/full:", {k: [round(x, 1) for x in v] for k, v in T.items()})
