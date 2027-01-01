"""bound.jsonl の集計: python3 tab.py [all]。線の判定と、群ごとの数"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent; B = Path(sys.argv.pop(sys.argv.index("-f") + 1)) if "-f" in sys.argv else D / "bound.jsonl"; P = json.load(open(D.parent / "structheur_20261218/probs.json")); P58 = set(P["P"])
O28 = set("app1-2 graphdraw-domain map10 n3div36 neos-2746589-doon neos-3216931-puriri neos-3555904-turama neos-4300652-rahue neos-5107597-kakapo nexp-150-20-8-5 rd-rplusc-21 satellites2-60-fs supportcase19 neos-5195221-niemur satellites2-40 traininstance2 lotsize neos-3024952-loue neos-1354092 sing44 50v-10 blp-ic98 leo1 milo-v12-6-r2-40-1 supportcase42 uct-subprob rail01 savsched1".split())
grp = lambda p: "28" if p in O28 else "P58" if p in P58 else "残り"
def ext(r, i, k0, k1, mm):
    """固定の割合の上乗せ (対照を引いた値)。サブ MIP の列は見た分から広げる"""
    if r.get(k1) is None or r[k1][i] is None or not r["nint"]: return None
    a = r[k1][i] - r[k0][i]; e = 0.
    for m in mm:      # 見ていない列は、見た列と同じ割合で固定できるとみる (乱数の順に見ているので)
        q = r.get(m)
        if q and q["seen"]: e += q["hit"][i] / q["seen"] * max(0, q["todo"] - q["seen"] - e)
    a = min(a + e, r["nint"] - r[k0][i])
    return a / r["nint"]
def rows():
    R = {}
    for l in open(B): r = json.loads(l); R[(r["problem"], r["st"])] = r
    for r in R.values():
        r["g"] = grp(r["problem"])
        if "L0" in r: r["e0"] = [ext(r, i, "rc0", "st0", ["mm0"]) for i in (0, 1)]; r["e1"] = [ext(r, i, "rc1", "st1", ["mm0", "mm1"]) for i in (0, 1)]; r["raw"] = [ext(r, i, "rc0", "st1", ["mm0", "mm1"]) for i in (0, 1)]
    return R
if __name__ == "__main__":
    R = rows(); S = [r for r in R.values() if "L0" in r]; pr = {r["problem"] for r in R.values()}; print("問題", len(pr), "LP 済み", sum("L" in r for r in R.values()), "LP の外れ", [r["problem"] for r in R.values() if r["st"] == "LP" and (r.get("err") or r.get("warn"))]); print("下界が最適値を越えた (誤り)", [(r["problem"], r["st"], r["over"]) for r in S if r.get("over")]); print("誤り", [(r["problem"], r["st"], r.get("err", "")[-80:]) for r in R.values() if r["st"] != "LP" and "L0" not in r])
    f = lambda v: "  —  " if v is None else f"{100 * v:5.1f}"
    for k in ("net", "knap", "gubknap", "fac", "comp", "comp2", "cut", "order"):
        T = [r for r in S if r["st"] == k]; print(k, "計", len(T), *(f"{g}: 下界5%↑ {sum((r['gain0'] or 0) >= .05 for r in T if r['g'] == g)}/{sum((r['gain1'] or 0) >= .05 for r in T if r['g'] == g)} 固定(i) {sum((r['e1'][0] or 0) >= .05 for r in T if r['g'] == g)} (ii) {sum((r['e1'][1] or 0) >= .05 for r in T if r['g'] == g)}" for g in ("28", "P58", "残り")), sep=" | ")
    print("問題 構造 群 下界 最初/動かした後 | 固定の上乗せ (i)(ii) 最初 | 対照を引いた後 (i)(ii) | 対照を引かない | 被約費用だけ (ii) | 見た割合")
    for r in sorted(S, key=lambda r: (r["st"], -(r["gain1"] or 0))):
        v = [r["gain0"], r["gain1"], *r["e0"], *r["e1"], *r["raw"]]
        if "all" in sys.argv or max(x or 0 for x in v) >= .05: print(f"{r['problem']:32s} {r['st']:7s} {r['g']:3s}", *map(f, v), f(r["rc0"][1] / r["nint"] if r["nint"] else None), "打切" if r["cut"] else "", r["its"], [f"{r[m]['seen']}/{r[m]['todo']}" for m in ("mm0", "mm1") if r.get(m)], r["subgap"] or "")
