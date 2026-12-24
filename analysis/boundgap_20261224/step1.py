"""手順 1: 既存の行 (600 秒) で、両方とも時間切れの問題の下界を比べる。
(A) rel240f の当方 対 rel240d の HiGHS (台が別)、(B) rel240d の当方 (古い版) 対 rel240d の HiGHS (同じ台で続けて回した)。
下界の差 = |最適値 - 下界| / max(1, |最適値|)。「同じ」は差が相対 1e-6 以内か、大きい方の 1% 以内。"""
import json, glob, math, sys
from pathlib import Path
A = Path(__file__).resolve().parents[1]
solu = json.loads((A / "rel240c_20261204/solu.json").read_text())


def rows(d, cfgs):
    out = {}
    for f in sorted(glob.glob(str(A / d / "res_*.jsonl"))):
        if "dup" in f or "highs" in Path(f).name: continue
        for l in open(f):
            r = json.loads(l)
            if r["cfg"] in cfgs and r["result"].get("bound") is not None or r["cfg"] in cfgs and "time" in str(r["result"].get("status")).lower():
                if (r["problem"], r["cfg"]) in out and not r.get("retake"): continue
                out[(r["problem"], r["cfg"])] = r
    return out


def tl(r): return "time" in str(r["result"]["status"]).lower()


def gap(r, opt):
    b = r["result"].get("bound")
    if b is None or not math.isfinite(b) or abs(b) > 1e29: return math.inf
    return abs(opt - b) / max(1.0, abs(opt))


def cmp(go, gh, tol=0.01):
    if go == gh or abs(go - gh) <= max(1e-6, tol * max(go if math.isfinite(go) else 0, gh if math.isfinite(gh) else 0)) and math.isfinite(go) and math.isfinite(gh): return 0
    return 1 if go > gh else -1  # 1 = HiGHS の下界が良い


if __name__ == "__main__":
    F = rows("rel240f_20261223", {"def_t1", "def_t4"})
    D = rows("rel240d_20261209", {"def_t1", "def_t4", "highs_t1", "highs_t4"})
    for t in ("t1", "t4"):
        for nm, O in (("A rel240f 対 rel240d HiGHS (別の台)", F), ("B rel240d 対 rel240d HiGHS (同じ台)", D)):
            c = {1: [], 0: [], -1: []}; n = 0; nob = []
            for p, s in solu.items():
                o, h = O.get((p, f"def_{t}")), D.get((p, f"highs_{t}"))
                if not o or not h or not tl(o) or not tl(h): continue
                if s.get("value") is None: nob.append(p); continue
                n += 1; c[cmp(gap(o, s["value"]), gap(h, s["value"]))].append(p)
            print(t, nm, "両方時間切れ", n, "HiGHS 良", len(c[1]), "当方良", len(c[-1]), "同じ", len(c[0]), "最適値なし", len(nob))
            if "-v" in sys.argv: print("   HiGHS 良:", " ".join(sorted(c[1])))
        same = [p for p in solu if (p, f"def_{t}") in D and (p, f"highs_{t}") in D and D[(p, f"def_{t}")]["cpu"] == D[(p, f"highs_{t}")]["cpu"] and D[(p, f"def_{t}")]["shard"] == D[(p, f"highs_{t}")]["shard"]]
        print("  B の組で同じ分担・同じ cpu:", len(same))
    # 負けの一覧 (1T): A (今の版、別の台) と B (同じ台) の両方で HiGHS が良いもの。大きさ = 残った差の比と、差の引き算
    L1 = []
    for p, s in solu.items():
        if s.get("value") is None: continue
        q = [F.get((p, "def_t1")), D.get((p, "def_t1")), D.get((p, "highs_t1"))]
        if not all(q) or not tl(q[2]): continue
        if not tl(q[0]): continue
        gf, gd, gh = (gap(r, s["value"]) for r in q)
        a, b = cmp(gf, gh), (cmp(gd, gh) if tl(q[1]) else None)
        L1.append(dict(p=p, gf=gf, gd=gd, gh=gh, a=a, b=b, nf=q[0]["result"]["nodes"], nh=D[(p, "highs_t1")]["result"]["nodes"],
                       rb=S if (S := q[0]["result"].get("root_bound")) is None else abs(s["value"] - S) / max(1, abs(s["value"]))))
    print("A かつ B で負け", sum(r["a"] == 1 and r["b"] == 1 for r in L1), "A だけ", sum(r["a"] == 1 and r["b"] != 1 for r in L1), "B だけ", sum(r["a"] != 1 and r["b"] == 1 for r in L1))
    big = lambda r: r["gf"] - r["gh"]
    both = sorted((r for r in L1 if r["a"] == 1 and r["b"] == 1), key=lambda r: -(1 if not math.isfinite(r["gf"]) else (r["gf"] - r["gh"]) / r["gf"]))
    for r in both:
        print(f"{r['p']:30s} gf {r['gf']:.3g} gd {r['gd']:.3g} gh {r['gh']:.3g} 根 {r['rb'] if r['rb'] is None else round(r['rb'], 5)} ノード {r['nf']} / {r['nh']}")
    (Path(__file__).parent / "losers_t1.json").write_text(json.dumps([r["p"] for r in both], indent=0) + "\n")
