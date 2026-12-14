"""rel240d: 既定 (def_t1・def_t4) が HiGHS・SCIP より大きく悪い問題を拾う (HEAD5 の依頼 2026-12-11、利用者の指示
「HiGHS・SCIP と比べて解や下界が大きく悪い問題が出れば調査しておいて」)。

同じスレッド数の相手 (1T: highs_t1・scip_t1、4T: highs_t4) と比べ、次のどれかに当たる組を出す。
  A. 相手は解けた (最適・実行不能) のに、既定は解けない。
  B. 両方とも解けず、最後の primal gap (solu.json の値 z* から見た相対差) が相手の 2 倍以上かつ 0.01 以上。
     下界も同じ形で比べる (下界の gap = |下界 - z*| / max(|下界|, |z*|))。
  C. 両方とも解けて、既定が相手の 3 倍以上遅い (既定が 10 秒以上のときだけ)。
あわせて、既定の答えの食い違い (最適値が z* (opt) と合わない・実行不能の取り違え) も出す。
killed (壁時計の上限の超過) は時間切れとして数える (README 6 節)。
調べ中の問題 (EXCLUDE) は外す。

使い方: python analysis/rel240d_20261209/worse.py [res_s*.jsonl ...]
"""
import glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
TL = 600.0
EXCLUDE = {"neos-4532248-waihi"}  # FinV が調べている (HEAD5、12-11)
# 調べ中 (HEAD5、12-11 16:00): 一覧では「調べ中」として分けて出す。savsched1 の OOM は HJZ2 が特定済み (LCGOBJSTEP)。
_INV = [  # (担当, 問題)。1 問に担当が 2 つあれば両方を出す
    ("HJZ2 (メモリ、LCGOBJSTEP)", ["savsched1"]),
    ("Gzxc (解の側)", ["bab2", "neos-2746589-doon", "rd-rplusc-21", "neos-848589", "map10", "map16715-04", "splice1k1",
                     "supportcase12", "eilA101-2", "supportcase10", "nursesched-medium-hint03", "app1-2",  # 後の 3 問は 12-11 18:04
                     "neos-5107597-kakapo", "cmflsp50-24-8-8", "neos-5188808-nattai",  # 12-11 20:03
                     "momentum1", "atlanta-ip", "traininstance2", "bppc4-08"]),  # 12-11 22:03
    ("H7if (下界・証明の側)", ["neos-2075418-temuka", "s250r10", "bab2", "physiciansched3-3", "square47", "s100",
                            "app1-2", "rail01", "supportcase42", "nursesched-medium-hint03",  # 後の 4 問は 12-11 18:04
                            "ic97_potential", "neos-5107597-kakapo",  # 12-11 20:03
                            "graphdraw-domain", "neos-3024952-loue", "neos-3656078-kumeu", "traininstance2"]),  # 12-11 22:03 (graphdraw-domain は 0.2.1 からの後退として優先)
]
_INV += [  # 12-12 00:08 (HEAD5)
    ("Gzxc (解の側)", ["trento1", "brazil3", "csched007"]),
    ("FcsJ (下界・証明の側)", ["nexp-150-20-8-5", "sct2", "csched007", "brazil3", "neos-4954672-berkel", "milo-v12-6-r2-40-1"]),
    ("Gzxc (LCG の時間、手間の数え漏れの直しの確かめ)", ["ex10", "qap10", "n2seq36q"]),  # n2seq36q は 12-12 00:39
]
_INV += [  # 12-12 04:08 (HEAD5)
    ("HJZ2 (600 秒前の打ち切り: not_solved・MEMCAP が time_limit と記録)", ["ran14x18-disj-8", "square41", "supportcase12", "s100", "neos-4413714-turia"]),
    ("FnawU (下界なし)", ["ns1644855", "ns1760995"]),
    ("FcsJ (既定が遅い、LCGTKX 既定化の後で再測)", ["app1-1", "ex9", "neos-1122047", "neos-1171448", "neos-2978193-inde",
                                                   "neos-3627168-kasai", "neos-911970", "nursesched-sprint02"]),
    ("Gzxc (worse_primal に追加、A・B)", ["CMS750_4", "k1mushroom", "neos-1456979", "neos-4413714-turia", "neos-4738912-atrato",
                                       "neos-873061", "net12", "pg5_34", "satellites2-60-fs", "tbfp-network", "tr12-30", "b1c1s1",
                                       "cvs16r128-89", "germanrr", "lotsize", "neos-631710", "roi5alpha10n8", "sorrell3",
                                       "supportcase18", "uccase9"]),
]
_INV += [  # 12-12 05:10 (HEAD5)
    ("FcsJ (worse_slow)", ["neos-933966", "swath1", "mc11", "neos-860300", "physiciansched6-2", "unitcal_7"]),
    ("FcsJ (worse_dual2)", ["rail507", "rococoC10-001000"]),
]
_INV += [  # 12-12 10:51 (HEAD5)
    ("FMjE (worse_dual3)", ["neos-4763324-toguru", "traininstance6", "neos-5195221-niemur", "netdiversion", "csched008"]),
    ("Gzxc (worse_primal)", ["irish-electricity", "neos-4387871-tavua"]),
]
INVESTIGATING = {}
for who, ps in _INV:
    for q in ps: INVESTIGATING[q] = INVESTIGATING[q] + "・" + who if q in INVESTIGATING else who
SOLU = json.loads((D.parent / "rel240c_20261204" / "solu.json").read_text())
files = sys.argv[1:] or [str(D / "res_s*.jsonl")]
R = {}
for f in files:
    for g in sorted(glob.glob(f)):
        for l in open(g, encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                R[(r["problem"], r["cfg"])] = r
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def obj(r): return num(r["result"].get("objective"))
def bnd(r): return num(r["result"].get("bound"))
def ref(p):
    s = SOLU.get(p)
    return (s["value"], s.get("kind")) if s and s.get("kind") in ("opt", "best") and s.get("value") is not None else (None, s.get("kind") if s else None)
def gap(z, zs):
    if z is None or zs is None: return 1.0
    if abs(z - zs) <= 1e-9 * max(1.0, abs(zs)): return 0.0
    if z * zs < 0: return 1.0
    return abs(z - zs) / max(abs(z), abs(zs))
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
def fmt(r, zs):
    o, b = obj(r), bnd(r)
    s = f"{st(r)} {t(r):.0f}s 解 {o if o is None else f'{o:.6g}'} 下界 {b if b is None else f'{b:.6g}'}"
    if zs is not None and not solved(r): s += f" (gap 解 {gap(o, zs):.3g}・下界 {gap(b, zs):.3g})"
    return s
PAIRS = [("def_t1", "highs_t1"), ("def_t1", "scip_t1"), ("def_t4", "highs_t4")]
probs = sorted({p for p, _ in R})
out = {"A": [], "B": [], "C": [], "X": [], "R": []}
for p in probs:
    if p in EXCLUDE: continue
    zs, kind = ref(p)
    for d in ("def_t1", "def_t4"):
        r = R.get((p, d))
        if r is None: continue
        if st(r) == "optimal" and kind == "opt" and obj(r) is not None and not same(obj(r), zs):
            out["X"].append(f"{p} {d}: 最適 {obj(r):.10g} だが z* (opt) = {zs:.10g}")
        if st(r) == "infeasible" and zs is not None:
            out["X"].append(f"{p} {d}: 実行不能と答えたが z* ({kind}) = {zs:.10g}")
        for c in ("highs_t1", "scip_t1", "highs_t4"):
            o = R.get((p, c))
            if o is None or c[-2:] != d[-2:]: continue
            if st(r) == "optimal" and st(o) == "infeasible" or st(r) == "infeasible" and st(o) == "optimal":
                out["X"].append(f"{p} {d} {st(r)} と {c} {st(o)} が衝突")
            if st(r) == "optimal" and st(o) == "optimal" and obj(r) is not None and obj(o) is not None and not same(obj(r), obj(o)):
                out["X"].append(f"{p} {d} 最適 {obj(r):.10g} と {c} 最適 {obj(o):.10g} が不一致")
    for d, c in PAIRS:
        r, o = R.get((p, d)), R.get((p, c))
        if r is None or o is None: continue
        if st(r) == "crash" and (p, d) not in {(q, e) for q, e, *_ in out["R"]}: out["R"].append((p, d, r.get("shard"), r.get("max_rss_mb"), r["result"].get("returncode")))
        line = f"{p} [{d} vs {c}] z*={zs if zs is None else f'{zs:.6g}'} ({kind}) | 既定 {fmt(r, zs)} | 相手 {fmt(o, zs)}"
        if solved(o) and not solved(r):
            out["A"].append(line)
        elif not solved(o) and not solved(r) and zs is not None:
            why = []
            for name, f in (("解", obj), ("下界", bnd)):
                gd, go = gap(f(r), zs), gap(f(o), zs)
                if gd >= 0.01 and gd >= 2 * go: why.append(f"{name} gap {gd:.3g} vs {go:.3g}")
            if why: out["B"].append(line + " | " + "・".join(why))
        elif solved(o) and solved(r) and t(r) >= 10 and t(r) >= 3 * max(t(o), 0.1):
            out["C"].append(line + f" | {t(r) / max(t(o), 0.1):.1f} 倍")
n = {d: sum(1 for (p, c) in R if c == d) for d in sorted({c for _, c in R})}
print(f"行 {len(R)}・問題 {len(probs)}・腕ごとの行数 {n}")
print(f"\n== crash ({len(out['R'])} 回)")
for p, d, k, m, rc in out["R"]: print(f"  {p} {d} 分担 {k} max_rss {m} MB rc {rc}" + (f"  [調べ中: {INVESTIGATING[p]}]" if p in INVESTIGATING else ""))
for k, title in (("X", "答えの食い違い"), ("A", "A. 相手は解けたのに既定は解けない"),
                 ("B", "B. 両方とも解けず、既定の gap が相手の 2 倍以上かつ 0.01 以上"), ("C", "C. 両方とも解けて、既定が 3 倍以上遅い")):
    new = [l for l in out[k] if l.split()[0] not in INVESTIGATING]
    old = [l for l in out[k] if l.split()[0] in INVESTIGATING]
    print(f"\n== {title} (新しい {len(new)} 組・調べ中 {len(old)} 組)")
    for l in new: print("  " + l)
    if old: print("  -- 調べ中: " + ", ".join(sorted({l.split()[0] + " (" + INVESTIGATING[l.split()[0]] + ")" for l in old})))
