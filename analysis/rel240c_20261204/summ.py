"""rel240c の集計 (analysis/rel240b_20261203/summ.py の写し): python analysis/rel240c_20261204/summ.py [res_s*.jsonl ...] → 標準出力 (README の表の元)。
比べる対: def/v021 と、def/prevdef (prevdef = rel240b の def、前の既定 d19f4afa3。台は違う) (分子 / 分母、1 より小さければ分子が速い)。スレッド別 (1・4) と集合別 (M 186 問・240 問全部、problems.json)。
計算は analysis/combo3_20261126/s2/summ.py と同じ:
- 比: ずらし幾何平均の比 (ずらし 10 秒、解けない回 (時間切れ・killed・crash) は上限 600 秒で数える)。問題ごとの log の比の平均と 95% 区間
  (1.96 × 標準誤差)。種は 1 つなので、区間は問題の間のばらつきだけ。
- 解けた数 (分母 → 分子) と、片方だけ解けた問題。1.25 倍超の遅れ・0.8 倍未満 (ずらした比) の問題の一覧。
- 食い違い: MIPLIB の既知の値 (solu.json) との不一致 (全部の行)、同じ (問題, スレッド) の設定の間の最適値の不一致・最適と実行不能の衝突。
- 時間切れの問題 (対の両方が解けなかった問題): 制限時間の時点の主ギャップ |z − z*| / max(|z|, |z*|) (解なし・符号が逆なら 1、
  z* は solu.json の opt・best の値、値のない問題は外す) の平均と、どちらが小さいかの勝ち負け。
- primal integral (Berthold): 主ギャップを [0, 600] で積分して 600 で割ったもの。暫定解の履歴 (行の result.trace、ENOMOTO_MIP_TRACE_INC) から作る。
  0.2.1 には履歴の診断がないので v021 を含まない対だけ。履歴の最初より前に最初の解 (first_solution_time・first_solution_objective) があれば先頭に足す。
  履歴の最後の値が最後の目的値と相対 1e-6 を超えて違う回 (成分に分けて解く経路などで履歴が欠ける、analysis/cpsat_20261202 の 1) は、
  その対を primal integral から外す (外した数を出す)。
- 600 秒を越えた回: 行の time (求解の呼び出しの時間) が上限を越えた回の数と、越えた幅の大きい順の一覧。"""
import collections, glob, json, math, os, sys
from pathlib import Path
D = Path(__file__).resolve().parent
TL, SH = 600.0, 10.0
# 取り直しの行 (res_retake_*.jsonl、run.py --retake=印) は、同じ回の元の行と差し替える。BEFORE=1 のときは取り直しを読まない (差し替えの前の集計)
BEFORE = os.environ.get("BEFORE") == "1"
# BEFORE=1: DLSTRICT の取り直し (dlfix) で差し替える前。square47 の取り直し (sq47、切れた入力の置き換え) はどちらでも使う
files = sys.argv[1:] or [str(D / "res_s*.jsonl"), str(D / "res_s*_tail.jsonl"), str(D / "res_retake_*.jsonl")]
# 切れた入力で解いた行 (外す。正しいファイルで取り直した行で置き換える): (問題, スレッド, 分担)。
# 分担 8 の台の .miplib_cache/square47.mps が展開の途中で切れていた (909901824 バイト、正しくは 1432073554 バイト・最後の行 ENDATA。
# analysis/sq47wrong_20261202)。その台で解いた square47 の 1T の 3 行 (v021・def・cand) は誤った入力の結果
BADINPUT = set()  # 切れた入力で解いた行 (問題, スレッド, 分担) を外すとき
R = {}
for f in files:
    for g in sorted(glob.glob(f)):
        for l in open(g, encoding="utf-8"):
            if l.strip():
                r = json.loads(l); key = (r["problem"], r["cfg"], r["seed"])
                if r["result"].get("status") == "sms_inactive": continue  # SMS=p が働かない問題の sms は測らない (new_def と同じ、README 2 節)
                if (r["problem"], r["cfg"][-2:], r.get("shard")) in BADINPUT and not r.get("retake"): continue
                # 同じ回の行が複数あれば (やり直し・組み替えの重なり)、crash・取得失敗でない行を優先し、その中では後の行
                if key in R and R[key].get("retake") and not r.get("retake"): continue  # 取り直しの行を優先
                if key not in R or r.get("retake") or str(r["result"].get("status") or "").lower() not in ("crash", "fetch_error"):
                    R[key] = r
PJ = json.loads((D / "problems.json").read_text())
SETS = [("M 186 問", set(PJ["M"])), ("240 問全部", set(PJ["all"]))]
# DEPEQ (既定 DEPDROP=s の従属な等式を探す段) の秒 (depeq_scan.py → depeq_s*.jsonl、各台で計測の後に測る。HEAD5 の依頼)。
# d19f4afa3 の DEPEQ は期限を見ずに長く回ることがあるので、DEPEQ_FLAG 秒 (既定 30) 以上の問題に印を付け、その問題を除いた集合の比も出す
DQ = {}
for g in sorted(glob.glob(str(D / "depeq_s*.jsonl"))):
    for l in open(g, encoding="utf-8"):
        if l.strip():
            r = json.loads(l); DQ[r["problem"]] = max(r["depeq_secs"] or [0.0])
DQ_FLAG = float(os.environ.get("DEPEQ_FLAG", "30"))
FLAGGED = {p for p, x in DQ.items() if x >= DQ_FLAG}
SETS.append((f"240 問から DEPEQ ≥ {DQ_FLAG:g} 秒の {len(FLAGGED)} 問を除く (DEPEQ を測った {len(DQ)} 問の中で)", set(PJ["all"]) - FLAGGED))
SOLU = json.loads((D / "solu.json").read_text())
print(f"DEPEQ を測った問題 {len(DQ)} / 240、{DQ_FLAG:g} 秒以上 {len(FLAGGED)} 問: " + ", ".join(f"{p} {DQ[p]:.0f}s" for p in sorted(FLAGGED, key=lambda q: -DQ[q])))
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def obj(r):
    v = r["result"].get("objective")
    return v if isinstance(v, (int, float)) and math.isfinite(v) else None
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
COMP = set()  # 最初の解が全体の履歴にない (成分分解の疑い) 回
def trace(r):
    """使える履歴 ([(秒, 値)]) か None (履歴が最後の目的値と合わない)"""
    res = r["result"]; tr = [(float(a), float(b)) for a, b in (res.get("trace") or [])]
    ft, fo = res.get("first_solution_time"), res.get("first_solution_objective")
    # 成分分解 (COMPSPLIT) で解いた回は first_solution_* に全体でなく成分の値が入る (GU3W の気づき、HEAD5 2026-12-03。cygnet で 17.8 秒・35)。
    # 全体の履歴 (MIP-INC) があれば、最初の解はその履歴のどれかの値と同じはずなので、履歴にない値の最初の解は先頭に足さず、印を付ける
    if isinstance(ft, (int, float)) and isinstance(fo, (int, float)) and (not tr or ft < tr[0][0]):
        if tr and not any(same(fo, z) for _, z in tr):
            # 成分の経路では全体の履歴が途中で出ず、最後 (上限の時点) に 1 行だけのことがある (supportcase12・physiciansched3-3 の d19f4afa)。
            # その回の PI は作れないので、対ごと PI から外す (外した数は表の「PI の組 (外した)」に出る)
            COMP.add((r["problem"], r["cfg"]))
            return None
        else:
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
print(f"取り直しの行 {dict(collections.Counter(r.get('retake') for r in R.values() if r.get('retake')))}" + ("、差し替えの前 (BEFORE=1)" if BEFORE else ""))
print(f"版 (ver 欄) {dict(collections.Counter(r.get('ver') for r in R.values()))}")
print(f"機械 {dict(collections.Counter(r.get('cpu') for r in R.values()))}")
odd = [(p, c, st(r)) for (p, c, s), r in sorted(R.items()) if st(r) in ("", "crash", "killed", "error", "fetch_error")]
print(f"crash・killed・取得失敗 {len(odd)}: {odd}")

# 食い違い
bad = []
for (p, c, s), r in sorted(R.items()):
    sol = SOLU.get(p); o = obj(r)
    if sol:
        if sol["kind"] == "inf" and (st(r) == "optimal" or o is not None):
            bad.append(f"{p} {c}: 既知は実行不能なのに {st(r)} {o}")
        if sol["kind"] == "opt" and st(r) == "infeasible":
            bad.append(f"{p} {c}: 既知の最適値 {sol['value']} があるのに実行不能")
        if sol["kind"] == "opt" and st(r) == "optimal" and o is not None and not same(o, sol["value"]):
            bad.append(f"{p} {c}: 最適値 {o} が既知の {sol['value']} と違う")
        if sol["kind"] in ("opt", "best") and o is not None and sol["value"] is not None and o < sol["value"] - 1e-6 * max(1.0, abs(sol["value"])):
            bad.append(f"{p} {c}: 解 {o} が既知の値 {sol['value']} より良い (MIPLIB は最小化)")
PAIRS = [("def", "v021"), ("def", "prevdef")]
# 前の既定 (rel240b の def、d19f4afa3) の行を prevdef_t1・prevdef_t4 として足す (比べの対だけに使い、後で外す)
_PREV = {}
for g in sorted(glob.glob(str(D.parent / "rel240b_20261203" / "res_s*.jsonl"))) + sorted(glob.glob(str(D.parent / "rel240b_20261203" / "res_retake_*.jsonl"))):
    for l in open(g, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r["cfg"].startswith("def_") and (r.get("retake") or (r["problem"], "prev" + r["cfg"], r["seed"]) not in _PREV):
                r = dict(r, cfg="prev" + r["cfg"]); _PREV[(r["problem"], r["cfg"], r["seed"])] = r
R.update(_PREV)
for th in ("t1", "t4"):
    for a_, b_ in PAIRS:
        for (p, c, s), a in sorted(R.items()):
            if c != f"{a_}_{th}" or (p, f"{b_}_{th}", s) not in R: continue
            b = R[(p, f"{b_}_{th}", s)]
            if st(a) == "optimal" and st(b) == "optimal" and obj(a) is not None and obj(b) is not None and not same(obj(a), obj(b)):
                bad.append(f"{p} {th}: {a_} の最適値 {obj(a)} 対 {b_} {obj(b)}")
            if {st(a), st(b)} == {"optimal", "infeasible"}:
                bad.append(f"{p} {th}: 最適と実行不能 ({a_} {st(a)}、{b_} {st(b)})")
# 誤答の注記 (誤答として数えたまま、分かっていることを添える)
NOTE = {}  # square47 の 1T の誤答は切れた入力が原因と分かったので、BADINPUT で外した
print(f"\n== 食い違い (誤答) {len(bad)} 件")
for x in bad: print("  ", x + (f"  [注: {NOTE[x.split()[0]]}]" if x.split()[0] in NOTE else ""))

for th, name in (("t1", "1 スレッド"), ("t4", "4 スレッド")):
    for a_, b_ in PAIRS:
        num, den = f"{a_}_{th}", f"{b_}_{th}"
        print(f"\n== {name}: {a_} / {b_} (1 より小さければ {a_} が速い)\n")
        print(f"| 集合 | 組 | 比 | 95% 区間 | 解けた数 {b_} → {a_} | {b_} だけ | {a_} だけ | 1.25 倍超の遅れ | 0.8 倍未満 |")
        print("|---|---:|---:|---|---|---:|---:|---:|---:|")
        detail = {}
        for sname, S in SETS:
            prs = sorted({p for (p, c, s) in R if c == num and p in S and (p, den, s) in R})
            if not prs:
                print(f"| {sname} | 0 | | | | | | | |"); continue
            lr = {p: math.log((t(R[(p, num, 1)]) + SH) / (t(R[(p, den, 1)]) + SH)) for p in prs}
            v = list(lr.values()); m = sum(v) / len(v)
            se = (sum((x - m) ** 2 for x in v) / (len(v) - 1)) ** 0.5 / len(v) ** 0.5 if len(v) > 1 else float("nan")
            nb = sum(solved(R[(p, den, 1)]) for p in prs); na = sum(solved(R[(p, num, 1)]) for p in prs)
            ob = [p for p in prs if solved(R[(p, den, 1)]) and not solved(R[(p, num, 1)])]
            oa = [p for p in prs if solved(R[(p, num, 1)]) and not solved(R[(p, den, 1)])]
            slow = sorted((p for p in prs if math.exp(lr[p]) > 1.25), key=lambda p: -lr[p])
            good = sorted((p for p in prs if math.exp(lr[p]) < 0.8), key=lambda p: lr[p])
            print(f"| {sname} | {len(prs)} | {math.exp(m):.3f} | [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}] | {nb} → {na} | {len(ob)} | {len(oa)} | {len(slow)} | {len(good)} |")
            detail[sname] = (prs, lr, ob, oa, slow, good)
        # 時間切れの問題: 主ギャップ (と v021 を含まない対は primal integral)
        print(f"\n時間切れの問題 (対の両方が解けなかった、既知の値のある問題):\n")
        print(f"| 集合 | 問題 | 主ギャップの平均 {b_} → {a_} | 主ギャップで {a_} 勝ち / 負け | PI の組 (外した) | PI の平均 {b_} → {a_} | PI で {a_} 勝ち / 負け |")
        print("|---|---:|---|---|---|---|---|")
        for sname, S in SETS:
            if sname not in detail: continue
            tl_p = [p for p in detail[sname][0] if not solved(R[(p, num, 1)]) and not solved(R[(p, den, 1)]) and ref(p) is not None]
            if not tl_p:
                print(f"| {sname} | 0 | | | | | |"); continue
            ga = {p: pgap(obj(R[(p, num, 1)]), ref(p)) for p in tl_p}; gb = {p: pgap(obj(R[(p, den, 1)]), ref(p)) for p in tl_p}
            w = sum(ga[p] < gb[p] - 1e-9 for p in tl_p); lo = sum(ga[p] > gb[p] + 1e-9 for p in tl_p)
            pi_s = "—"; pi_m = "—"; pi_w = "—"
            if b_ != "v021":
                pa = {p: pint(R[(p, num, 1)], ref(p)) for p in tl_p}; pb = {p: pint(R[(p, den, 1)], ref(p)) for p in tl_p}
                ok = [p for p in tl_p if pa[p] is not None and pb[p] is not None]
                pi_s = f"{len(ok)} ({len(tl_p) - len(ok)})"
                if ok:
                    pi_m = f"{sum(pb[p] for p in ok) / len(ok):.4f} → {sum(pa[p] for p in ok) / len(ok):.4f}"
                    pi_w = f"{sum(pa[p] < pb[p] - 1e-9 for p in ok)} / {sum(pa[p] > pb[p] + 1e-9 for p in ok)}"
            print(f"| {sname} | {len(tl_p)} | {sum(gb.values()) / len(tl_p):.4f} → {sum(ga.values()) / len(tl_p):.4f} | {w} / {lo} | {pi_s} | {pi_m} | {pi_w} |")
        if "240 問全部" in detail:
            prs, lr, ob, oa, slow, good = detail["240 問全部"]
            tag = lambda p: "M" if p in SETS[0][1] else "残り"
            f = lambda p: f"{p} ({tag(p)}) {math.exp(lr[p]):.2f}: {a_} {desc(R[(p, num, 1)])} / {b_} {desc(R[(p, den, 1)])}"
            print(f"\n{b_} だけ解けた {len(ob)}: " + "; ".join(f(p) for p in ob))
            print(f"{a_} だけ解けた {len(oa)}: " + "; ".join(f(p) for p in oa))
            print(f"1.25 倍超の遅れ {len(slow)} 問 (240 問全部、比の大きい順):")
            for p in slow: print("  ", f(p))
            print(f"0.8 倍未満 {len(good)} 問 (240 問全部、比の小さい順):")
            for p in good: print("  ", f(p))

for _k in _PREV: R.pop(_k, None)
# 解なしの後退の候補 (親の依頼、2026-12-02): def か cand が解なし (目的値なし、実行不能は除く) で、同じ (問題, スレッド) の v021 に解がある組。
# de61ce3414 の DLSTRICT の `e` で COMPSPLIT を通る一部の問題が解なしで終わる (lectsched-5-obj・academictimetablesmall の 4T、Gm3w が直す)。
# 直した版でこの組だけ 3 設定そろえて取り直す予定なので一覧にする
print("\n== def が解なしで、v021 に解がある組")
for th in ("t1", "t4"):
    for p in sorted({p for (p, c, s) in R if c == f"v021_{th}"}):
        v = R.get((p, f"v021_{th}", 1))
        if v is None or obj(v) is None: continue
        miss = [c for c in ("def",) if (p, f"{c}_{th}", 1) in R and obj(R[(p, f"{c}_{th}", 1)]) is None and st(R[(p, f"{c}_{th}", 1)]) != "infeasible"]
        if miss:
            print(f"   {p} {th}: " + "; ".join(f"{c} {desc(R[(p, f'{c}_{th}', 1)])}" for c in miss) + f" / v021 {desc(v)} 目的値 {obj(v)}")

# 成分分解の疑いの回 (最初の解が全体の履歴にない。PI から外す)
for (p, c, s_), r in sorted(R.items()): trace(r)
print(f"\n== 成分分解の疑い (first_solution_* が全体の履歴 MIP-INC にない回、PI から外した) {len(COMP)} 回: " + ", ".join(f"{p} {c}" for p, c in sorted(COMP)))
# 600 秒を越えた回
over = sorted(((r["result"].get("time") or 0) - TL, p, c, r.get("wall")) for (p, c, s), r in R.items() if (r["result"].get("time") or 0) > TL)
print(f"\n== 上限 600 秒を越えた回 (求解の呼び出しの時間) {len(over)} 回、設定ごと {dict(sorted(collections.Counter(c for _, _, c, _ in over).items()))}")
for d, p, c, w in sorted(over, reverse=True)[:30]:
    print(f"   {p} {c}: +{d:.1f} 秒 (wall {w})")
kl = [(p, c) for (p, c, s), r in sorted(R.items()) if st(r) == "killed"]
print(f"打ち切り (上限 + 300 秒で killed) {len(kl)}: {kl}")
