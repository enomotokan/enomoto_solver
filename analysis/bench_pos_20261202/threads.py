"""1 スレッド → 4 スレッドの伸び: python threads.py > threads.txt
A. 当方 (rel240_20261202、240 問・600 秒・種 1、def・cand・v021): 同じ問題の 1T と 4T の時間の比 (t1 / t4) を、問題の型
   (analysis/cpsat_20261202/kinds.json の kind: 整数だけ = bin・int、混合 = mixed) と難しさ ((t1, t4) の速い方の時間で分ける。片方の時間で
   分けると平均への回帰で比が偏るので、対称な速い方を使う) ごとに出す。どちらかが解けた問題の SGM (解けなかった側は 600 秒) と、
   両方解けた問題だけの幾何平均、解けた数。
B. 当方と CP-SAT (cpsat_20261202、60 秒・種 1): 同じ物差しで 1T → 4T。CP-SAT の optimal は連続変数を含む問題では元の問題の証明に
   ならない (cpsat の README 3 節) ので、CP-SAT は整数だけの問題に限る (当方も同じ集合で並べる)。証明が既知の値と食い違う回は解けなかった扱い。
"""
import glob, json, math
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
K = json.load(open(A / "cpsat_20261202/kinds.json"))
SOLU = json.load(open(A / "cpsat_20261202/solu.json")) if (A / "cpsat_20261202/solu.json").exists() else {}

def sgm(ts, sh):
    return math.exp(sum(math.log(t + sh) for t in ts) / len(ts)) - sh if ts else float("nan")

def gmean(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else float("nan")

def kind(p):
    k = K.get(p, {}).get("kind")
    return "整数だけ" if k in ("bin", "int") else "混合" if k == "mixed" else "?"

def table(pairs, tl, label, bins):
    """pairs: {問題: ((t1, ok1), (t4, ok4))}"""
    print(f"\n### {label} (上限 {tl:g} 秒)")
    print("| 集合 | 問題 | 解けた 1T → 4T | SGM の比 t1/t4 (shift 1) | SGM の比 (shift 10) | 両方解けた問題 | その幾何平均 t1/t4 | 四分位 |")
    print("|---|---:|---|---:|---:|---:|---:|---|")
    groups = [("全部", lambda p, a, b: True)]
    groups += [(k, (lambda kk: lambda p, a, b: kind(p) == kk)(k)) for k in ("整数だけ", "混合")]
    for lo, hi, name in bins:
        groups.append((name, (lambda lo, hi: lambda p, a, b: (a[1] or b[1]) and lo <= min(a[0] if a[1] else tl, b[0] if b[1] else tl) < hi)(lo, hi)))
    for name, f in groups:
        ps = [p for p, (a, b) in pairs.items() if f(p, a, b)]
        any_ = [p for p in ps if pairs[p][0][1] or pairs[p][1][1]]
        both = [p for p in ps if pairs[p][0][1] and pairs[p][1][1]]
        if not ps: continue
        t1 = [pairs[p][0][0] if pairs[p][0][1] else tl for p in any_]
        t4 = [pairs[p][1][0] if pairs[p][1][1] else tl for p in any_]
        rs = sorted(max(pairs[p][0][0], 0.01) / max(pairs[p][1][0], 0.01) for p in both)
        q = (lambda a: f"{rs[min(len(rs) - 1, int(a * len(rs)))]:.2f}") if rs else (lambda a: "-")
        s1 = sgm(t1, 1) / sgm(t4, 1) if any_ else float("nan")
        s10 = sgm(t1, 10) / sgm(t4, 10) if any_ else float("nan")
        print(f"| {name} | {len(ps)} | {sum(pairs[p][0][1] for p in ps)} → {sum(pairs[p][1][1] for p in ps)} | {s1:.2f} | {s10:.2f} | "
              f"{len(both)} | {gmean(rs):.2f} | {q(0.25)} / {q(0.5)} / {q(0.75)} |")

def rel240():
    rows = {}
    for f in sorted(glob.glob(str(A / "rel240_20261202/res_s*.jsonl"))):
        for l in open(f):
            if not l.strip(): continue
            r = json.loads(l)
            st = str(r["result"].get("status") or "").lower()
            ok = st in ("optimal", "infeasible")
            rows[(r["problem"], r["cfg"])] = (min(r["result"].get("time") or 600.0, 600.0) if ok else 600.0, ok)
    print("## A. 当方の 1T → 4T (rel240、240 問・600 秒・種 1、差し替え前)")
    bins = [(0, 10, "易しい (速い方 < 10 秒)"), (10, 100, "中 (10〜100 秒)"), (100, 600, "難しい (100〜600 秒)")]
    for c in ("def", "cand", "v021"):
        pairs = {p: (rows[(p, c + "_t1")], rows[(p, c + "_t4")]) for p, cc in rows if cc == c + "_t1" and (p, c + "_t4") in rows}
        table(pairs, 600.0, f"{c}", bins)
        both_un = sum(1 for a, b in pairs.values() if not a[1] and not b[1])
        print(f"(両方とも解けなかった問題 {both_un} は SGM に入れない)")

def cpsat():
    rows = {}
    files = sorted(glob.glob(str(A / "cpsat_20261202/res_s*.jsonl")))
    for extra in ("res_fix.jsonl", "res_retrace.jsonl"):  # 取り直しの行で置き換える (cpsat の summ.py と同じ順)
        if (A / "cpsat_20261202" / extra).exists(): files.append(str(A / "cpsat_20261202" / extra))
    for f in files:
        for l in open(f):
            if not l.strip(): continue
            r = json.loads(l)
            st = str(r["result"].get("status") or "").lower()
            ok = st in ("optimal", "infeasible")
            # 既知の値と食い違う証明は解けなかった扱い (実行不能が既知の問題はこの比べにないので、infeasible は誤り)
            z, s = r["result"].get("objective"), SOLU.get(r["problem"])
            zs = s.get("value") if isinstance(s, dict) else s
            if ok and st == "infeasible": ok = False
            if ok and z is not None and isinstance(zs, (int, float)) and abs(z - zs) > 1e-6 * max(1.0, abs(z), abs(zs)): ok = False
            t = r["result"].get("wall") or r["result"].get("time") or 60.0
            rows[(r["problem"], r["solver"], r["threads"])] = (min(t, 60.0) if ok else 60.0, ok)
    print("\n## B. 当方と CP-SAT の 1T → 4T (cpsat_20261202、60 秒・種 1)")
    bins = [(0, 1, "易しい (速い方 < 1 秒)"), (1, 10, "中 (1〜10 秒)"), (10, 60, "難しい (10〜60 秒)")]
    for sv, only_int in (("ours", False), ("ours", True), ("cpsat", True)):
        pairs = {p: (rows[(p, sv, 1)], rows[(p, sv, 4)]) for (p, s, t) in rows if s == sv and t == 1 and (p, sv, 4) in rows
                 and (not only_int or kind(p) == "整数だけ")}
        table(pairs, 60.0, f"{'当方' if sv == 'ours' else 'CP-SAT'}{' (整数だけの問題)' if only_int else ' (全部)'}", bins)

if __name__ == "__main__":
    rel240()
    cpsat()

def to4():
    """C. Mittelmann の並列ソルバーを 4 スレッドにそろえる見積り。12 (SCIPCO は 10) → 4 スレッドで時間が g 倍になると置き、
    Mittelmann の秒 × g / F (F は SCIP の橋の SGM 合わせ) を 600 秒で打ち切って、当方の rel240 の 4T と並べる。逐次の SCIP は g = 1。
    g は公開の伸びが無いソルバー (COPT・Optverse) もあるので、幅 1.0〜1.6 で動かす (README 9 節の出どころ)。"""
    import sys
    sys.path.insert(0, str(D))
    import pos
    mitt, _ = pos.read_mitt()
    loc = {}
    for k in ("scip_loc", "rel240_def_t4", "rel240_cand_t4", "rel240_v021_t4"):
        d, pat, cfg = pos.LOCAL[k]
        loc[k], _ = pos.read_local(d, pat, cfg)
    # F: SCIP の橋の SGM 合わせ (pos.py と同じ計算)
    P = [p for p in loc["scip_loc"] if p in mitt["scip"]]
    tgt = pos.sgm([loc["scip_loc"][p][0] if loc["scip_loc"][p][1] else 600.0 for p in P])
    lo_, hi_ = 0.01, 100.0
    for _ in range(100):
        mid = math.sqrt(lo_ * hi_)
        v = pos.sgm([min(mitt["scip"][p][0] / mid, 600.0) if mitt["scip"][p][1] else 600.0 for p in P])
        lo_, hi_ = (mid, hi_) if v > tgt else (lo_, mid)
    F = mid
    print(f"\n## C. Mittelmann の並列ソルバーを 4 スレッドにそろえた見積り (F = {F:.2f}、600 秒相当、時間 × g)")
    for setname, PP in (("240 問", sorted(loc["rel240_def_t4"])), ("186 問", sorted(P))):
        print(f"\n### {setname}")
        print("| g (12→4 スレッドで時間が何倍) | COPT | Optverse | HiGHS 1.16 | SCIPCO | FiberSCIP | SCIP 10 (g=1) | 当方 def_t4 | cand_t4 | v021_t4 |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for g in (1.0, 1.25, 1.5, 1.6):
            def ms(s):
                gg = 1.0 if s == "scip" else (g ** (math.log(10 / 4) / math.log(3)) if s == "scipco" else g)
                ts = [min(mitt[s][p][0] * gg / F, 600.0) if mitt[s][p][1] else 600.0 for p in PP]
                return pos.sgm(ts), sum(t < 600.0 for t in ts)
            base = ms("copt")[0]
            cells = []
            for s in ("copt", "optverse", "highs", "scipco", "fscip", "scip"):
                v, c = ms(s); cells.append(f"{v / base:.2f} ({c})")
            for k in ("rel240_def_t4", "rel240_cand_t4", "rel240_v021_t4"):
                ts = [loc[k][p][0] if loc[k][p][1] else 600.0 for p in PP]
                cells.append(f"**{pos.sgm(ts) / base:.2f}** ({sum(loc[k][p][1] for p in PP)})")
            print(f"| {g:.2f} | " + " | ".join(cells) + " |")
        print("(値は COPT (同じ g) の SGM との比、括弧は解けた数。SCIPCO は 10 → 4 スレッドなので g^(log 2.5 / log 3))")

if __name__ == "__main__":
    to4()
