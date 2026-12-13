"""rel240d の集計 (analysis/rel240c_20261204/summ.py をもとに): python analysis/rel240d_20261209/summ.py → 標準出力 (README の表の元)。
比べる対 (分子 / 分母、1 より小さければ分子が速い):
- 1 スレッド: def/scip・def/highs・def/v021・def/nolcg (nolcg/def の逆向きでなく def/nolcg。1 より小さければ LCG が効いている)
- 4 スレッド: def/highs・def/v021・def/nolcg (SCIP は 1T だけ)
集合は M 186 問と 240 問全部 (problems.json)。
- 読む行: res_s*.jsonl (持ち主 res_sK・手伝い res_sK_tail・手伝い 2 res_sK_tail2 の名前順) と res_retake_*.jsonl。
  同じ回の行が複数あれば、取り直しの行を優先し、その中では crash でない行、その中では後の行 (K14 の uct-subprob v021_t1 は
  GtSC の行より FPUQ の res_s14_tail2 の行が後に読まれて優先される。HEAD5 12-12 08:52)。
- 状態: highs の "Time limit reached" は時間切れ。killed (wall が上限 + 300 秒を越えて止めた回)・crash (v021 の OOM 2 回・def の savsched1 の OOM)・
  not_solved (def の 600 秒前の打ち切り、HJZ2 が調べ中) は解けない回として上限 600 秒で数える (README 6 節)。
- 台のまじり: 対の 2 つの回の cpu 欄が違えば、その対からその問題を外す (取り直しの行で 9 腕がそろった問題は外れない)。外した組は一覧に出す。
- 計算 (rel240c と同じ): ずらし幾何平均の比 (ずらし 10 秒)、問題ごとの log の比の平均と 95% 区間 (1.96 × 標準誤差、種 1 つ)。
  解けた数、片方だけ解けた問題、1.25 倍超の遅れ・0.8 倍未満の問題。
  時間切れの問題 (対の両方が解けなかった、solu.json に値のある問題): 主ギャップ |z − z*| / max(|z|, |z*|) と双対ギャップ (bound で同じ式) の平均と勝ち負け。
  primal integral は履歴 (result.trace) のある def・nolcg の対だけ。
- 食い違い: solu.json との不一致と、同じ (問題, スレッド) の対の最適値の不一致・最適と実行不能の衝突。
- 記録の最良より悪い答え: result.trace の最良が返した答えより良い回 (許容誤差の内の丸めは除く。見つけた解の取りこぼしの疑い)。"""
import collections, glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
TL, SH = 600.0, 10.0
ARMS = ["def_t1", "nolcg_t1", "v021_t1", "highs_t1", "scip_t1", "def_t4", "nolcg_t4", "v021_t4", "highs_t4"]
files = sys.argv[1:] or [str(D / "res_s*.jsonl"), str(D / "res_retake_*.jsonl")]
R = {}
for f in files:
    for g in sorted(glob.glob(f)):
        for l in open(g, encoding="utf-8"):
            if not l.strip(): continue
            r = json.loads(l); key = (r["problem"], r["cfg"], r["seed"])
            if key in R and R[key].get("retake") and not r.get("retake"): continue
            if key not in R or r.get("retake") or str(r["result"].get("status") or "").lower() != "crash":
                R[key] = r
PJ = json.loads((D / "problems.json").read_text())
SETS = [("M 186 問", set(PJ["M"])), ("240 問全部", set(PJ["all"]))]
SOLU = json.loads((D.parent / "rel240c_20261204" / "solu.json").read_text())
def st(r):
    s = str(r["result"].get("status") or "").lower()
    return "time_limit" if s == "time limit reached" else s
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def obj(r): return num(r["result"].get("objective"))
def bnd(r): return num(r["result"].get("bound"))
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
def desc(r): return f"{st(r)} {t(r):.1f}s"
def ref(p):
    s = SOLU.get(p)
    return s["value"] if s and s.get("kind") in ("opt", "best") and s.get("value") is not None else None
def pgap(z, zs):
    if z is None or zs is None: return 1.0
    if abs(z - zs) <= 1e-9 * max(1.0, abs(zs)): return 0.0
    if z * zs < 0: return 1.0
    return abs(z - zs) / max(abs(z), abs(zs))
def trace(r):
    res = r["result"]; tr = [(float(a), float(b)) for a, b in (res.get("trace") or [])]
    ft, fo = res.get("first_solution_time"), res.get("first_solution_objective")
    if isinstance(ft, (int, float)) and isinstance(fo, (int, float)) and (not tr or ft < tr[0][0]):
        if tr and not any(same(fo, z) for _, z in tr): return None
        tr = [(ft, fo)] + tr
    o = obj(r)
    if o is None: return tr if not tr else None
    if not tr or not same(tr[-1][1], o): return None
    return tr
def pint(r, zs):
    tr = trace(r)
    if tr is None: return None
    acc, tp, gp = 0.0, 0.0, 1.0
    for a, z in tr:
        a = min(a, TL); acc += gp * (a - tp); tp, gp = a, pgap(z, zs)
    return (acc + gp * (TL - tp)) / TL

print(f"行 {len(R)}、設定ごと {dict(sorted(collections.Counter(c for _, c, _ in R).items()))}")
print(f"取り直しの行 {dict(collections.Counter(r.get('retake') for r in R.values() if r.get('retake')))}")
print(f"版 (ver 欄) {dict(collections.Counter(r.get('ver') for r in R.values()))}")
print(f"機械 {dict(collections.Counter(r.get('cpu') for r in R.values()))}")
miss = [(p, a) for p in sorted(PJ["all"]) for a in ARMS if (p, a, 1) not in R]
print(f"足りない回 {len(miss)}: {miss[:40]}{' …' if len(miss) > 40 else ''}")
odd = [(p, c, st(r), r.get("max_rss_mb")) for (p, c, s), r in sorted(R.items()) if st(r) in ("", "crash", "killed", "error", "not_solved")]
print(f"crash・killed・not_solved {len(odd)} (どれも解けない回として数える): {odd}")
mixed = {p: sorted({R[(p, a, 1)].get("cpu") for a in ARMS if (p, a, 1) in R}) for p in PJ["all"]}
mixed = {p: v for p, v in mixed.items() if len(v) > 1}
print(f"9 腕の台がまじった問題 {len(mixed)}: " + "; ".join(f"{p} " + " / ".join(f"{a}:{(R[(p, a, 1)].get('cpu') or '')[-18:]}" for a in ARMS if (p, a, 1) in R) for p in sorted(mixed)))

bad = []
for (p, c, s), r in sorted(R.items()):
    sol = SOLU.get(p); o = obj(r)
    if not sol: continue
    if sol["kind"] == "inf" and (st(r) == "optimal" or o is not None): bad.append(f"{p} {c}: 既知は実行不能なのに {st(r)} {o}")
    if sol["kind"] == "opt" and st(r) == "infeasible": bad.append(f"{p} {c}: 既知の最適値 {sol['value']} があるのに実行不能")
    if sol["kind"] == "opt" and st(r) == "optimal" and o is not None and not same(o, sol["value"]): bad.append(f"{p} {c}: 最適値 {o} が既知の {sol['value']} と違う")
    if sol["kind"] in ("opt", "best") and o is not None and sol["value"] is not None and o < sol["value"] - 1e-6 * max(1.0, abs(sol["value"])):
        bad.append(f"{p} {c}: 解 {o} が既知の値 {sol['value']} より良い (MIPLIB は最小化)")
PAIRS = {"t1": [("def", "scip"), ("def", "highs"), ("def", "v021"), ("def", "nolcg")], "t4": [("def", "highs"), ("def", "v021"), ("def", "nolcg")]}
for th, prs_ in PAIRS.items():
    for a_, b_ in prs_:
        for p in sorted(PJ["all"]):
            a, b = R.get((p, f"{a_}_{th}", 1)), R.get((p, f"{b_}_{th}", 1))
            if not a or not b: continue
            if st(a) == "optimal" and st(b) == "optimal" and obj(a) is not None and obj(b) is not None and not same(obj(a), obj(b)):
                bad.append(f"{p} {th}: {a_} の最適値 {obj(a)} 対 {b_} {obj(b)}")
            if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} {th}: 最適と実行不能 ({a_} {st(a)}、{b_} {st(b)})")
print(f"\n== 食い違い (誤答) {len(bad)} 件")
for x in bad: print("  ", x)

# 暫定解の記録 (result.trace、MIP-INC。最小化形・定数項込み) の最良が、返した答えより良い回 (見つけた解を答えに残せていない。
# analysis/lockfill_20261213 7 節の neos-4532248-waihi: PRECHAIN の 102.2 を失い 628.2 を返した、の型を拾う。HEAD5 12-13)。
# 向きは記録の最後の値と答えの符号で決め (最後の値が -答え に近ければ最大化)、許容誤差の内の丸め ([`same`] と同じ 1e-6 の相対) は除く
lost = []
for (p, c, s_), r in sorted(R.items()):
    tr = r["result"].get("trace") or []
    o = obj(r)
    if not tr or o is None: continue
    zs = [float(b) for _, b in tr]
    sg = -1.0 if same(zs[-1], -o) and not same(zs[-1], o) else 1.0
    zb, zo = min(zs), sg * o
    if zb < zo and not same(zb, zo):
        lost.append(f"{p} {c}: 記録の最良 {sg * zb:.10g} / 返した答え {o:.10g} ({st(r)})")
print(f"\n== 記録の最良より悪い答えを返した回 (見つけた解の取りこぼしの疑い。成分分解の記録のずれも含む) {len(lost)} 件")
for x in lost: print("  ", x)

SUMMARY = []
for th, name in (("t1", "1 スレッド"), ("t4", "4 スレッド")):
    for a_, b_ in PAIRS[th]:
        nu, de = f"{a_}_{th}", f"{b_}_{th}"
        print(f"\n== {name}: {a_} / {b_} (1 より小さければ {a_} が速い)\n")
        print(f"| 集合 | 組 | 比 | 95% 区間 | 解けた数 {b_} → {a_} | {b_} だけ | {a_} だけ | 1.25 倍超の遅れ | 0.8 倍未満 |")
        print("|---|---:|---:|---|---|---:|---:|---:|---:|")
        detail = {}; drop = []
        for sname, S in SETS:
            prs = []
            for p in sorted(S):
                a, b = R.get((p, nu, 1)), R.get((p, de, 1))
                if not a or not b: continue
                if a.get("cpu") != b.get("cpu"): drop.append(p); continue
                prs.append(p)
            if not prs: print(f"| {sname} | 0 | | | | | | | |"); continue
            lr = {p: math.log((t(R[(p, nu, 1)]) + SH) / (t(R[(p, de, 1)]) + SH)) for p in prs}
            v = list(lr.values()); m = sum(v) / len(v)
            se = (sum((x - m) ** 2 for x in v) / (len(v) - 1)) ** 0.5 / len(v) ** 0.5 if len(v) > 1 else float("nan")
            nb = sum(solved(R[(p, de, 1)]) for p in prs); na = sum(solved(R[(p, nu, 1)]) for p in prs)
            ob = [p for p in prs if solved(R[(p, de, 1)]) and not solved(R[(p, nu, 1)])]
            oa = [p for p in prs if solved(R[(p, nu, 1)]) and not solved(R[(p, de, 1)])]
            slow = sorted((p for p in prs if math.exp(lr[p]) > 1.25), key=lambda p: -lr[p])
            good = sorted((p for p in prs if math.exp(lr[p]) < 0.8), key=lambda p: lr[p])
            print(f"| {sname} | {len(prs)} | {math.exp(m):.3f} | [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}] | {nb} → {na} | {len(ob)} | {len(oa)} | {len(slow)} | {len(good)} |")
            detail[sname] = (prs, lr, ob, oa, slow, good)
            nos = lambda c: sum(obj(R[(p, c, 1)]) is None and st(R[(p, c, 1)]) != "infeasible" for p in prs)
            SUMMARY.append((name, f"{a_}/{b_}", sname, len(prs), math.exp(m), math.exp(m - 1.96 * se), math.exp(m + 1.96 * se), nb, na, nos(de), nos(nu)))
        if drop: print(f"\n台が違うので外した組: {sorted(set(drop))}")
        print(f"\n時間切れの問題 (対の両方が解けなかった、既知の値のある問題):\n")
        print(f"| 集合 | 問題 | 主ギャップの平均 {b_} → {a_} | 主で {a_} 勝ち / 負け | 双対ギャップの平均 {b_} → {a_} | 双対で {a_} 勝ち / 負け | PI の組 (外した) | PI の平均 {b_} → {a_} | PI で {a_} 勝ち / 負け |")
        print("|---|---:|---|---|---|---|---|---|---|")
        for sname, S in SETS:
            if sname not in detail: continue
            tl_p = [p for p in detail[sname][0] if not solved(R[(p, nu, 1)]) and not solved(R[(p, de, 1)]) and ref(p) is not None]
            if not tl_p: print(f"| {sname} | 0 | | | | | | | |"); continue
            ga = {p: pgap(obj(R[(p, nu, 1)]), ref(p)) for p in tl_p}; gb = {p: pgap(obj(R[(p, de, 1)]), ref(p)) for p in tl_p}
            da = {p: pgap(bnd(R[(p, nu, 1)]), ref(p)) for p in tl_p}; db = {p: pgap(bnd(R[(p, de, 1)]), ref(p)) for p in tl_p}
            wl = lambda x, y: f"{sum(x[p] < y[p] - 1e-9 for p in tl_p)} / {sum(x[p] > y[p] + 1e-9 for p in tl_p)}"
            pi_s = pi_m = pi_w = "—"
            if b_ == "nolcg":
                pa = {p: pint(R[(p, nu, 1)], ref(p)) for p in tl_p}; pb = {p: pint(R[(p, de, 1)], ref(p)) for p in tl_p}
                ok = [p for p in tl_p if pa[p] is not None and pb[p] is not None]
                pi_s = f"{len(ok)} ({len(tl_p) - len(ok)})"
                if ok:
                    pi_m = f"{sum(pb[p] for p in ok) / len(ok):.4f} → {sum(pa[p] for p in ok) / len(ok):.4f}"
                    pi_w = f"{sum(pa[p] < pb[p] - 1e-9 for p in ok)} / {sum(pa[p] > pb[p] + 1e-9 for p in ok)}"
            print(f"| {sname} | {len(tl_p)} | {sum(gb.values()) / len(tl_p):.4f} → {sum(ga.values()) / len(tl_p):.4f} | {wl(ga, gb)} | "
                  f"{sum(db.values()) / len(tl_p):.4f} → {sum(da.values()) / len(tl_p):.4f} | {wl(da, db)} | {pi_s} | {pi_m} | {pi_w} |")
        if "240 問全部" in detail:
            prs, lr, ob, oa, slow, good = detail["240 問全部"]
            tag = lambda p: "M" if p in SETS[0][1] else "残り"
            f = lambda p: f"{p} ({tag(p)}) {math.exp(lr[p]):.2f}: {a_} {desc(R[(p, nu, 1)])} / {b_} {desc(R[(p, de, 1)])}"
            print(f"\n{b_} だけ解けた {len(ob)}: " + "; ".join(f(p) for p in ob))
            print(f"{a_} だけ解けた {len(oa)}: " + "; ".join(f(p) for p in oa))
            print(f"1.25 倍超の遅れ {len(slow)} 問 (240 問全部、比の大きい順):")
            for p in slow: print("  ", f(p))
            print(f"0.8 倍未満 {len(good)} 問 (240 問全部、比の小さい順):")
            for p in good: print("  ", f(p))

print("\n== まとめ (比は分子 / 分母のずらし幾何平均の比、1 より小さければ def が速い)\n")
print("| スレッド | 対 | 集合 | 組 | 比 | 95% 区間 | 解けた数 (分母 → def) | 解なし (分母 → def) |")
print("|---|---|---|---:|---:|---|---|---|")
for name, pr, sname, n, m, lo, hi, nb, na, sb, sa in SUMMARY:
    print(f"| {name} | {pr} | {sname} | {n} | {m:.3f} | [{lo:.3f}, {hi:.3f}] | {nb} → {na} | {sb} → {sa} |")
over = sorted(((r["result"].get("time") or 0) - TL, p, c, r.get("wall")) for (p, c, s), r in R.items() if (r["result"].get("time") or 0) > TL + 5)
print(f"\n== 上限 600 秒を 5 秒より多く越えた回 (求解の呼び出しの時間) {len(over)} 回、設定ごと {dict(sorted(collections.Counter(c for _, _, c, _ in over).items()))}")
for d, p, c, w in sorted(over, reverse=True)[:20]: print(f"   {p} {c}: +{d:.1f} 秒 (wall {w})")
