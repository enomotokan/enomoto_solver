"""集計: python analysis/regprobe_20261208/summ.py [res.jsonl] → 標準出力 (Markdown)。analysis/rcrow_20261208/summ.py の写しで、
腕 Apic・Apiclu を A と比べる。
- 1 回ごと: 解く秒 T (解けなければ上限)、最適解が出た時刻 t* (暫定解の履歴で既知の最適値に着いた最初の時刻)、証明の秒 T − t*。
- 腕ごと: 解けた数、ずらし 10 秒の幾何平均比 [95%] (問題ごとに種を平均してから)、証明の秒の幾何平均比、根の下界が A より上がった・下がった組。
- REGPROBE の数え (腕・スレッド数ごとの和): 段 p・c (領域の組・LP で除いた組・固定)、段 i (暫定解の更新ごとの固定)、
  u (GAP1 の LCG の形の節・連鎖・溜めた下界)、l (条件つきの下界の出どころごと: 溜めた・取り出した長さ 1/2/3 以上・手間)。
- KNOWSCOPE の cond_lb・gap1_lits (木の衝突の溜めに入った数、印ごとの和)。
- 木の刈り (0 番のスレッドの LCGPROOF の終わりの行): ノード・学んだ節で刈った数 (lit_pruned) の割合。
- 誤答: 既知の値との不一致、同じ組の A との最適値の不一致・最適と実行不能の衝突。"""
import collections, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
SOLU = {}
for f in (WT / "analysis/rel240c_20261204/solu.json", WT / "analysis/candp2_20261203/solu.json"):
    if f.exists():
        for k, v in json.loads(f.read_text()).items(): SOLU.setdefault(k, v)
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= r["tl"] + 1e-6
def T(r): return min(r["result"]["time"], r["tl"]) if solved(r) else r["tl"]
def same(a, b, tol=1e-6): return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def topt(r):
    if st(r) == "infeasible": return 0.0
    so = SOLU.get(r["problem"], {}); tr = r["result"].get("trace") or []
    v = so.get("value") if so.get("kind") == "opt" else (r["result"].get("objective") if st(r) == "optimal" else None)
    if v is None: return None
    return next((t for t, z in tr if same(z, v, 1e-7)), None)


def regp(r):
    for x in r["result"].get("ext") or []:
        if x.startswith("REGPROBE: "): return json.loads(x[len("REGPROBE: "):])
    return None


def know(r):
    for x in r["result"].get("ext") or []:
        if x.startswith("KNOWSCOPE: "): return json.loads(x[len("KNOWSCOPE: "):])
    return None


def endline(r):
    """LCGPROOF の最後の行の数 (再スタートの前の分は足さない。割合を見るだけ)"""
    pf = (r["result"].get("lcg") or {}).get("proof") or []
    if not pf: return None
    f = pf[-1].split()[3:]
    return {f[i]: f[i + 1] for i in range(0, len(f) - 1, 2)}


bad = []
ARMS = ["Apic", "Apiclu"]
print("# 領域のプロービング (REGPROBE) の計測の集計\n")
for th in ("t4", "t1"):
    print(f"## {th[1]}T\n")
    print("| 腕 (相手 A) | 組 | 解けた (A → 腕) | ずらし 10 秒の比 [95%] | 証明の秒の比 (組) | 根の下界 上がった / 下がった |")
    print("|---|---:|---|---|---|---|")
    for arm in ARMS:
        N, B = f"{arm}_{th}", f"A_{th}"
        keys = sorted({(p, s) for (p, c, s) in R if (p, N, s) in R and (p, B, s) in R})
        if not keys: continue
        byp = collections.defaultdict(list)
        for p, s in keys: byp[p].append(s)
        lg = [sum(math.log((T(R[(p, N, s)]) + 10) / (T(R[(p, B, s)]) + 10)) for s in ss) / len(ss) for p, ss in byp.items()]
        n = len(lg); m = sum(lg) / n
        h = 1.96 * (sum((x - m) ** 2 for x in lg) / (n - 1)) ** 0.5 / n ** 0.5 if n > 1 else float("nan")
        pl = []
        up = dn = 0
        for p, s in keys:
            a, b = R[(p, N, s)], R[(p, B, s)]
            ta, tb = topt(a), topt(b)
            if ta is not None and tb is not None and solved(a) and solved(b):
                pl.append(math.log((T(a) - ta + 1) / (T(b) - tb + 1)))
            ra, rb = a["result"].get("root_bound"), b["result"].get("root_bound")
            if isinstance(ra, (int, float)) and isinstance(rb, (int, float)) and math.isfinite(ra) and math.isfinite(rb) and not same(ra, rb, 1e-6):
                # 最小化に直した向き (objective の符号は問題のまま。根の下界は最小化の形で出ている)
                if ra > rb: up += 1
                else: dn += 1
            oa, ob = a["result"].get("objective"), b["result"].get("objective")
            if st(a) == st(b) == "optimal" and oa is not None and ob is not None and not same(oa, ob): bad.append(f"{p} {N} 種{s}: {oa} 対 {B} {ob}")
            if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} {N} 種{s}: {st(a)} 対 {B} {st(b)}")
            so = SOLU.get(p)
            if so and so.get("kind") == "opt" and st(a) == "optimal" and oa is not None and not same(oa, so["value"]): bad.append(f"{p} {N} 種{s}: {oa} 対 既知 {so['value']}")
            if so and so.get("kind") == "inf" and st(a) == "optimal": bad.append(f"{p} {N} 種{s}: optimal 対 既知 実行不能")
        pr = f"{math.exp(sum(pl) / len(pl)):.3f} ({len(pl)})" if pl else "-"
        na = sum(solved(R[(p, N, s)]) for p, s in keys); nb = sum(solved(R[(p, B, s)]) for p, s in keys)
        print(f"| {arm} | {len(keys)} | {nb} → {na} | {math.exp(m):.3f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}] | {pr} | {up} / {dn} |")
    print()
    # 秒が A と 20% 以上 (かつ 2 秒以上) 違う問題 (種の平均)
    print(f"### {th[1]}T 秒が A と大きく違う問題 (種の平均、ずらし 10 秒で 20% 以上)\n")
    print("| 問題 | A | Apic | Apiclu |")
    print("|---|---|---|---|")
    for p in sorted({p for (p, c, s) in R if c.endswith(th)}):
        av = {}
        for arm in ["A"] + ARMS:
            ts = [T(R[(p, f"{arm}_{th}", s)]) for s in (1, 2) if (p, f"{arm}_{th}", s) in R]
            av[arm] = (sum(ts) / len(ts), sum(not solved(R[(p, f"{arm}_{th}", s)]) for s in (1, 2) if (p, f"{arm}_{th}", s) in R)) if ts else None
        if not av["A"] or not all(av.values()): continue
        if any(abs(math.log((av[a][0] + 10) / (av["A"][0] + 10))) > math.log(1.2) for a in ARMS):
            print(f"| {p} | " + " | ".join(f"{av[a][0]:.1f}{'' if not av[a][1] else f' (未 {av[a][1]})'}" for a in ["A"] + ARMS) + " |")
    print()
    # REGPROBE の数え
    print(f"### {th[1]}T REGPROBE の数え (腕ごとの和、回数 = 行のある回)\n")
    for arm in ARMS:
        S = collections.Counter(); L = {k: [0] * 6 for k in ("l_gap1", "l_region", "l_strong")}; n = 0; act = collections.Counter()
        K = collections.Counter()
        for (p, c, s), r in R.items():
            if c != f"{arm}_{th}": continue
            g = regp(r)
            if g is None: continue
            n += 1
            for k, v in g.items():
                if isinstance(v, list):
                    L[k] = [a + b for a, b in zip(L[k], v)]
                else:
                    S[k] += v
            for k in ("p_fixed", "c_fixed", "i_fixed", "u_clauses", "u_fixed", "u_lb", "l_updates"):
                if g.get(k): act[k] += 1
            if g.get("l_gap1", [0] * 6)[2:5] != [0, 0, 0] or g.get("l_region", [0] * 6)[2:5] != [0, 0, 0] or g.get("l_strong", [0] * 6)[2:5] != [0, 0, 0]: act["l_taken"] += 1
            kn = know(r) or {}
            for st_ in ("cond_lb", "gap1_lits"):
                if st_ in kn: K[st_] += sum(kn[st_].values()); act[st_] += bool(sum(kn[st_].values()))
        print(f"- {arm} ({n} 回)")
        print(f"  - p: 組 {S['p_pairs']}、ふるいで除いた {S['p_sieve']}、LP {S['p_lp']} 回で除いた {S['p_lp_dead']}、固定 {S['p_fixed']} (固定の出た回 {act['p_fixed']})、両側とも消えた {S['p_both']}")
        print(f"  - c: 組 {S['c_pairs']}、ふるい {S['c_sieve']}、LP {S['c_lp']} 回で除いた {S['c_lp_dead']}、固定 {S['c_fixed']} (回 {act['c_fixed']})")
        print(f"  - i: 暫定解の更新 {S['i_updates']}、固定 {S['i_fixed']} (回 {act['i_fixed']})")
        print(f"  - u: 節 {S['u_clauses']} (回 {act['u_clauses']})、そのうち固定と同じ {S['u_clause_is_fix']}、証明の行なし {S['u_no_proof']}、連鎖 {S['u_chain']} (固定 {S['u_fixed']}、回 {act['u_fixed']})、溜めた下界 {S['u_lb']}")
        upd = S["l_updates"]
        for k in ("l_gap1", "l_region", "l_strong"):
            v = L[k]; tk = v[2] + v[3] + v[4]
            print(f"  - l {k[2:]}: 溜めた {v[0]} (u0 が有限 {v[1]})、取り出した {tk} (長さ 1: {v[2]}、2: {v[3]}、3 以上: {v[4]})、更新あたり {tk / upd if upd else 0:.2f}、手間 {v[5]:.3e} ticks")
        print(f"  - l: 暫定解の更新 (取り出しを試みた) {upd}、取り出しのあった回 {act['l_taken']}")
        print(f"  - KNOWSCOPE: cond_lb {K['cond_lb']} (回 {act['cond_lb']})、gap1_lits {K['gap1_lits']} (回 {act['gap1_lits']})")
    print()
    # 木の刈り
    print(f"### {th[1]}T 木の刈り (0 番のスレッドの LCGPROOF の最後の行の和)\n")
    print("| 腕 | 回 | ノード | lit_pruned | 割合 | prune_bound | lcg_conf |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for arm in ["A"] + ARMS:
        S = collections.Counter(); n = 0
        for (p, c, s), r in R.items():
            if c != f"{arm}_{th}": continue
            e = endline(r)
            if not e: continue
            n += 1
            for k in ("nodes", "lit_pruned", "prune_bound", "lcg_conf"): S[k] += float(e.get(k, 0))
        print(f"| {arm} | {n} | {S['nodes']:.0f} | {S['lit_pruned']:.0f} | {S['lit_pruned'] / S['nodes'] if S['nodes'] else 0:.3f} | {S['prune_bound']:.0f} | {S['lcg_conf']:.0f} |")
    print()
print(f"誤答・食い違い {len(bad)}: {bad[:30]}")
