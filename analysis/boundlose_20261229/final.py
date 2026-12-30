"""9 節の集計: python3 final.py → final.md。終わりの下界の g と解の g、根が終わった秒 (木の始まりの壁の秒)、根の終わりの g、節点数。
「縮み」= 1 − g(腕) ÷ g(既定)。並び 2 つとも 5% 以上なら得が残る。"""
import collections, gzip, json, math, re
from pathlib import Path
import split as S
import arms_lib as A
D = Path(__file__).resolve().parent; R = {}
for l in open(D / "res5.jsonl"): r = json.loads(l); R[r["p"], r["q"], *r["arm"].split("_")] = r
f = lambda x: "-" if x is None or not math.isfinite(x) else f"{x:.4g}"  # noqa: E731
def gx(p, v):
    try: v = float(v)
    except (TypeError, ValueError): return math.inf
    return S.g(p, v) if math.isfinite(v) else math.inf
out = ["| 問題 | スレッド | 並び | 腕 | 状態 | 根のカットのラウンド | 終わりの秒 | 根の終わりの g | 終わりの g | 縮み | 解の g | 節点 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]; W = collections.defaultdict(dict)
for (p, q, a, t), r in sorted(R.items(), key=lambda x: (x[0][0], x[0][3], x[0][1], ("def", "c30", "c50", "tonly", "ronly", "sonly", "alt").index(x[0][2]))):
    if r.get("status") == "crash": out.append(f"| {p} | {t} | {q} | {a} | 異常終了 |" + " |" * 7); continue
    c = A.root_ours(p, q, f"{a}_{t}"); g = gx(p, r["bound"]); d = R.get((p, q, "def", t)); s = 1 - g / gx(p, d["bound"]) if d and gx(p, d["bound"]) > 0 else math.nan
    if a != "def": W[p, t, a][q] = (s, gx(p, r["objective"]), gx(p, d["objective"]) if d else None)
    out.append(f"| {p} | {t} | {q} | {a} | {r['status'][:10]} | {len(c)} | {f(c[-1][0]) if c else '-'} | {f(c[-1][1]) if c else '-'} | {f(g)} | {'' if a == 'def' else f(s)} | {f(gx(p, r['objective']))} | {r['nodes']} |")
out += ["", "| 問題 | スレッド | 腕 | 縮み (q0・q1) | 得が残る | 解の g 既定→腕 (q0・q1) |", "|---|---|---|---|---|---|"]
for (p, t, a), v in sorted(W.items()):
    out.append(f"| {p} | {t} | {a} | {'・'.join(f(v[q][0]) for q in sorted(v))} | {('はい' if all(x[0] >= .05 for x in v.values()) else 'いいえ') if len(v) == 2 else '途中'} | {'・'.join(f(v[q][2]) + '→' + f(v[q][1]) for q in sorted(v))} |")
(D / "final.md").write_text("\n".join(out) + "\n"); print("\n".join(out))
