"""手順 1 の続き: HiGHS の時間の軸を 1.4・2 倍に延ばす (= HiGHS のログの 600/1.4・600/2 秒の時点の下界と当方の 600 秒を比べる)。
材料: gapsplit_20261221 の同じ台で続けて回したログ (1T・600 秒・種 1・HiGHS 1.16.1、当方 fb97e6038) と、rel240f の当方の行。
下界の差は step1.py と同じ。"""
import json, math
from pathlib import Path
import logparse as L, step1 as S
A = S.A; solu = S.solu
F = S.rows("rel240f_20261223", {"def_t1"}); D = S.rows("rel240d_20261209", {"def_t1", "highs_t1"})
G = {}
for f in (A / "gapsplit_20261221").glob("res_s*.jsonl"):
    for l in open(f):
        r = json.loads(l); G[(r["problem"], r.get("solver") or r.get("cfg") or r.get("kind"))] = r
print({k[1] for k in G})


def at(pts, t):
    b = None
    for x in pts:
        if x[0] <= t: b = x[1]
    return b


rowsout = []
for p, s in solu.items():
    hl = A / f"gapsplit_20261221/logs/{p}_highs.log.gz"
    if s.get("value") is None or not hl.exists() or (p, "def_t1") not in F: continue
    if not (S.tl(F[(p, "def_t1")]) and S.tl(D[(p, "highs_t1")])): continue
    h = L.highs(hl); opt = s["value"]; g = lambda b: abs(opt - b) / max(1, abs(opt)) if b is not None and math.isfinite(b) else math.inf
    g0 = G.get((p, "ours"), {}).get("result", {}).get("bound")
    row = dict(p=p, o_f=S.gap(F[(p, "def_t1")], opt), o_g=g(g0), h_d=S.gap(D[(p, "highs_t1")], opt), h600=g(at(h["pts"], 601)), h429=g(at(h["pts"], 429)), h300=g(at(h["pts"], 300)))
    rowsout.append(row)
print("両方時間切れで gapsplit のログのある問題", len(rowsout))
for ok, nm in (("o_g", "同じ台の当方 (gapsplit)"), ("o_f", "rel240f の当方")):
    for hk in ("h_d", "h600", "h429", "h300"):
        c = [S.cmp(r[ok], r[hk]) for r in rowsout]
        print(f"{nm:26s} 対 {hk:5s}: HiGHS 良 {c.count(1)} 当方良 {c.count(-1)} 同じ {c.count(0)}")
for r in sorted(rowsout, key=lambda r: -(r["o_g"] - r["h600"]) if math.isfinite(r["o_g"]) and math.isfinite(r["h600"]) else 0):
    print(f"{r['p']:30s} 当方f {r['o_f']:.4g} 当方g {r['o_g']:.4g} | HiGHS d {r['h_d']:.4g} 600 {r['h600']:.4g} 429 {r['h429']:.4g} 300 {r['h300']:.4g}")
