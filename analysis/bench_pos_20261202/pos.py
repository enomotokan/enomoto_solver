"""公開の Mittelmann MILP ベンチマーク (MIPLIB 2017 benchmark 240 問、12 スレッド・7200 秒) と手元の結果を、手元の HiGHS・SCIP を橋にして照らす。
python pos.py [手元の札 ...] > pos.txt   (札を省くと既定の組。札の形は 「名前=ディレクトリ:ファイルの型:設定[:集合]」、下の LOCAL を参照)

1. raw/modified.*.res (Mittelmann のソルバーごとの結果) を読み、shift 10 秒の SGM (Mittelmann の表の unscal) と解けた数を出し直して表と合うか確かめる。
2. 橋: 手元の SCIP (vsscip_20261117、SCIP 10.0.2・1 スレッド・600 秒) と HiGHS (vshighs_20261117、HiGHS 1.15.1・4 スレッド・600 秒) と、
   Mittelmann の SCIP 10.0.0・HiGHS 1.16.0 の、共通の問題 (両方で解けて、手元の時間が 1 秒以上) の時間の比の幾何平均 F (= Mittelmann / 手元)。
   F には機械の速さ・版・スレッド数・問題の加工 (Mittelmann は SCIP で行・列を乱して軽い presolve をかけた版) の違いがまとめて入る。
3. 見積り (600 秒の手元の世界にそろえる): Mittelmann の各ソルバーの時間を F で割って手元の秒に直し、600 秒で打ち切って、
   手元の当方の行と同じ問題の集合で解けた数と SGM (shift 10) を並べる。F は SCIP の橋・HiGHS の橋の 2 通り (幅として見る)。
4. 問題ごとの比: 共通の問題で、当方 / 手元の橋 と Mittelmann の各ソルバー / Mittelmann の橋 を同じ物差しで比べる (SGM の比)。
"""
import glob, json, math, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
TL_M, TL_L, SH = 7200.0, 600.0, 10.0

def read_mitt():
    """{ソルバー: {問題: (秒, 解けたか)}}、{ソルバー: 版の行}"""
    out, ver = {}, {}
    for f in sorted(glob.glob(str(D / "raw/modified.*.res"))):
        key = Path(f).name.split(".")[1]
        rows = {}
        for l in open(f):
            if l.startswith("@01"): ver[key] = l[4:].strip()
            if not l.startswith("p_"): continue
            c = l.split()
            name, t, st = c[0][2:], float(c[5]), c[6]
            ok = st == "ok"
            rows[name] = (min(t, TL_M) if ok else TL_M, ok)
        out[key] = rows
    return out, ver

def solved_local(r):
    s = str(r["result"].get("status") or "").lower()
    return s in ("optimal", "infeasible", "optimal solution found", "problem proven infeasible")

def read_local(d, pat, cfg, seed=1):
    """{問題: (秒, 解けたか)}、種 seed の行だけ"""
    out, meta = {}, set()
    for f in sorted(glob.glob(str(A / d / pat))):
        for l in open(f):
            if not l.strip(): continue
            r = json.loads(l)
            if r["cfg"] != cfg or r.get("seed", 1) != seed: continue
            ok = solved_local(r)
            tl = float(r.get("tl", TL_L))
            out[r["problem"]] = (min(r["result"].get("time") or tl, tl) if ok else tl, ok)
            if r.get("cpu"): meta.add(r["cpu"])
            if r.get("ver"): meta.add(r["ver"])
    return out, meta

def sgm(ts, sh=SH):
    return math.exp(sum(math.log(t + sh) for t in ts) / len(ts)) - sh if ts else float("nan")

def gmean(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else float("nan")

LOCAL = {  # 札: (ディレクトリ, ファイルの型, 設定)
    "scip_loc": ("vsscip_20261117", "res_M_s*.jsonl", "scip"),
    "highs_loc": ("vshighs_20261117", "res_[MA]_s*.jsonl", "highs"),
    "v019_t4@vsscip": ("vsscip_20261117", "res_M_s*.jsonl", "def"),
    "v019_t1@vsscip": ("vsscip_20261117", "res_M_s*.jsonl", "def_t1"),
    "v019_t4@vshighs": ("vshighs_20261117", "res_[MA]_s*.jsonl", "def"),
    "final_t4": ("final_20261118", "res_M_s*.jsonl", "def"),
    "final_t1": ("final_20261118", "res_M_s*.jsonl", "def_t1"),
    "rel240_def_t1": ("rel240_20261202", "res_s*.jsonl", "def_t1"),
    "rel240_def_t4": ("rel240_20261202", "res_s*.jsonl", "def_t4"),
    "rel240_cand_t1": ("rel240_20261202", "res_s*.jsonl", "cand_t1"),
    "rel240_cand_t4": ("rel240_20261202", "res_s*.jsonl", "cand_t4"),
    "rel240_v021_t1": ("rel240_20261202", "res_s*.jsonl", "v021_t1"),
    "rel240_v021_t4": ("rel240_20261202", "res_s*.jsonl", "v021_t4"),
}
# 橋: 手元の札 → Mittelmann の札
BRIDGE = {"scip_loc": "scip", "highs_loc": "highs"}

def main():
    mitt, ver = read_mitt()
    print("== 1. Mittelmann (12 スレッド・7200 秒、240 問、shift 10 の SGM。表の unscal と解けた数に合うかの確かめ)")
    best = min(sgm([t for t, _ in mitt[s].values()]) for s in mitt)
    for s in mitt:
        ts = [t for t, _ in mitt[s].values()]
        print(f"  {s:9s} {ver[s]:28s} 問題 {len(ts)} 解けた {sum(o for _, o in mitt[s].values()):3d}  SGM {sgm(ts):7.1f}  比 {sgm(ts) / best:5.2f}")

    loc = {}
    for k, (d, pat, cfg) in LOCAL.items():
        rows, meta = read_local(d, pat, cfg)
        if rows: loc[k] = rows
        if rows: print(f"  手元 {k}: {len(rows)} 問 解けた {sum(o for _, o in rows.values())}{(" " + " / ".join(sorted(meta))[:120]) if meta else ""}")

    print("\n== 2. 橋の係数 F = Mittelmann の秒 / 手元の秒 (両方で解けて、手元が 1 秒以上の問題の幾何平均)")
    F = {}
    for lk, mk in BRIDGE.items():
        if lk not in loc: continue
        rs = sorted(mitt[mk][p][0] / loc[lk][p][0] for p in loc[lk]
                    if p in mitt[mk] and loc[lk][p][1] and mitt[mk][p][1] and loc[lk][p][0] >= 1.0)
        F[lk] = gmean(rs)
        q = lambda a: rs[min(len(rs) - 1, int(a * len(rs)))]
        print(f"  {lk} → {mk}: 共通 {len(rs)} 問、F = {F[lk]:.2f} (四分位 {q(0.25):.2f} / {q(0.5):.2f} / {q(0.75):.2f}、"
              f"手元だけ解けた {sum(1 for p in loc[lk] if p in mitt[mk] and loc[lk][p][1] and not mitt[mk][p][1])}、"
              f"Mittelmann だけ (7200 秒で) 解けた {sum(1 for p in loc[lk] if p in mitt[mk] and not loc[lk][p][1] and mitt[mk][p][1])})")
        # もう 1 通り: 橋のソルバー自身で、Mittelmann の時間を F で割って 600 秒で打ち切った SGM が手元の SGM に一致する F (共通に解けた問題だけで
        # 比を取ると易しい問題に偏るので、打ち切りまで含めて合わせる)。二分法 (F が大きいほど手元の秒が小さく、SGM は単調に減る)
        P = [p for p in loc[lk] if p in mitt[mk]]
        tgt = sgm([loc[lk][p][0] if loc[lk][p][1] else TL_L for p in P])
        def g(f): return sgm([min(mitt[mk][p][0] / f, TL_L) if mitt[mk][p][1] else TL_L for p in P])
        lo_, hi_ = 0.01, 100.0
        for _ in range(100):
            mid = math.sqrt(lo_ * hi_)
            if g(mid) > tgt: lo_ = mid
            else: hi_ = mid
        F[lk + "/sgm"] = mid
        print(f"    SGM 合わせ: F = {mid:.2f} (手元の {mk} の SGM {tgt:.1f}、その F での Mittelmann の {mk} の解けた数 "
              f"{sum(1 for p in P if mitt[mk][p][1] and mitt[mk][p][0] / mid < TL_L)} / 手元 {sum(loc[lk][p][1] for p in P)})")

    # 当方の行は 150 問以上そろった札だけ (rel240 は計測の途中だと数問しかない)
    ours = [k for k in loc if k not in BRIDGE and len(loc[k]) >= 150]
    print("\n  (並べる当方の札: " + "・".join(ours) + "。150 問に満たず外した札: " + ("・".join(k for k in loc if k not in BRIDGE and k not in ours) or "なし") + ")")
    # 240 問そろった札は、240 問の並びに加えて、橋のある 186 問だけの並びも出す (以前の行と同じ集合で比べるため)
    B186 = set(loc["scip_loc"]) if "scip_loc" in loc else set()
    runs = [(k, None) for k in ours] + [(k, "186") for k in ours if len(set(loc[k]) - B186) > 0 and B186]
    for ok_, sub in runs:
        P = sorted(p for p in loc[ok_] if p in mitt["copt"] and (sub is None or p in B186))
        print(f"\n== 3. 600 秒の手元の世界での並び: 当方 {ok_} の {len(P)} 問{' (186 問の部分)' if sub else ''} (Mittelmann の時間を F で割り、600 秒で打ち切り)")
        for lk, f in F.items():
            rows = []
            for s in mitt:
                ts = [mitt[s][p][0] / f if mitt[s][p][1] else math.inf for p in P]
                ts = [min(t, TL_L) if t <= TL_L else TL_L for t in ts]
                rows.append((sgm(ts), f"Mittelmann {s}", sum(t < TL_L for t in ts)))
            for k in [ok_] + [b for b in BRIDGE if b in loc]:
                if all(p in loc[k] for p in P):
                    ts = [loc[k][p][0] if loc[k][p][1] else TL_L for p in P]
                    rows.append((sgm(ts), f"手元 {k}", sum(loc[k][p][1] for p in P)))
            rows.sort()
            print(f"  F は {lk} の橋 ({f:.2f}):")
            for g, n, c in rows:
                mark = " ←" if n == f"手元 {ok_}" else ""
                print(f"    {n:28s} 解けた {c:3d}  SGM {g:7.1f}  COPT 比 {g / rows[0][0]:5.2f}{mark}")

        print(f"  問題ごとの比で見る (当方 / 手元の橋 の SGM 比 × Mittelmann の 橋 / 各ソルバー の SGM 比 = 当方 / 各ソルバー、どちらも 600 秒相当で打ち切り):")
        for fk in F:
            lk = fk.split("/")[0]; mk = BRIDGE[lk]
            if lk not in loc: continue
            Q = [p for p in P if p in loc[lk]]
            def cap(t): return min(t, TL_L)
            ours_t = [loc[ok_][p][0] if loc[ok_][p][1] else TL_L for p in Q]
            br_t = [loc[lk][p][0] if loc[lk][p][1] else TL_L for p in Q]
            r_ob = sgm(ours_t) / sgm(br_t)
            line = []
            for s in mitt:
                ms = [cap(mitt[s][p][0] / F[fk]) if mitt[s][p][1] else TL_L for p in Q]
                mb = [cap(mitt[mk][p][0] / F[fk]) if mitt[mk][p][1] else TL_L for p in Q]
                line.append(f"{s} {r_ob * sgm(mb) / sgm(ms):.2f}")
            print(f"    F {fk} ({F[fk]:.2f}、{len(Q)} 問): 当方 / 手元の {mk} = {r_ob:.2f}、当方 / 各ソルバー: " + "、".join(line))

if __name__ == "__main__":
    main()
