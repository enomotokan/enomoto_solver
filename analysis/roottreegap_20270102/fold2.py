"""畳みの前後でログから読める物を全部並べる: python3 -I fold2.py <ログの所> → fold2.md・fold2.json。公開ログの COPT の全部の問題。
畳み = 開いた節が 20 以上から 35% 以下に落ちた行 (節の数は変わらないか 1 行分だけ進む)。反復の累計 = LPit/n × 節。"""
import json, math, re, statistics as st, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import ts
from common import *
B_, cur = {}, None
for l in open(next(Path(sys.argv[1]).glob("*copt.*.out")), errors="replace"):
    if m := re.match(r"@01 modified/p_(.+)\.mps", l): cur = m[1]; B_[cur] = []
    elif cur: B_[cur].append(l.rstrip("\n"))
def rows(T):
    R = []
    for l in T:
        t = l[1:].split() if l[:1] in " H*" else []
        if len(t) == 8 and ts.cnt(t[0]) is not None and ts.secs(t[-1]) is not None: R.append(dict(h=l[0], n=ts.cnt(t[0]), a=ts.cnt(t[1]), ipn=ts.num(t[2]) if t[2] != "--" else None, frac=ts.cnt(t[3]), lb=ts.num(t[4]), ub=ts.num(t[5]), t=ts.secs(t[7])))
    return R
EV, PR = [], {}
med = lambda v: st.median(v) if v else float("nan")
for p, T in B_.items():
    R = rows(T)
    if not R: continue
    solved = any("status" in l.lower() and "optimal" in l.lower() for l in T[-80:]); nmax = R[-1]["n"]; tr = [r for r in R if r["n"] > 0]; PR[p] = dict(solved=solved, n=nmax, t=R[-1]["t"], ev=[]); i = 0; z = R[-1]["ub"]
    while i + 1 < len(R):
        a, b = R[i], R[i + 1]
        if a["n"] > 0 and a["a"] >= 20 and b["a"] <= .35 * a["a"] and b["n"] >= a["n"]:
            j = i + 1
            while j + 1 < len(R) and R[j + 1]["n"] == b["n"] and R[j + 1]["a"] <= 2: j += 1 # 節の数が止まったまま続く行
            stall = R[i + 1:j + 1] if b["a"] <= 2 else []
            lb = [r["lb"] for r in stall if r["lb"] is not None]; k = next((r for r in R[j + 1:] if r["n"] > b["n"]), None); it = lambda r: r["ipn"] * r["n"] if r["ipn"] is not None else None
            n0 = a["n"]; at = lambda n: next((r["lb"] for r in reversed(R) if r["n"] <= n and r["lb"] is not None), None); rt = [r for r in R if r["n"] == 0 and r["lb"] is not None]
            c = lambda u, v: 100 * (v - u) / (z - u) if None not in (u, v, z) and abs(z - u) > 1e-9 * max(1, abs(z)) else None
            e = dict(p=p, n=n0, n2=b["n"], a0=a["a"], a1=b["a"], stall_rows=len(stall), stall_secs=(stall[-1]["t"] - a["t"]) if stall else None, secs_before=a["t"], secs_gap=(k or R[j])["t"] - a["t"], lb_stall=c(lb[0], lb[-1]) if len(lb) > 1 else (0.0 if stall else None),
                     it0=it(a), it1=it(k) if k else None, dn=(k["n"] - a["n"]) if k else None, ipn0=a["ipn"], frac0=a["frac"], frac1=b["frac"], frac_root=next((r["frac"] for r in reversed(R) if r["n"] == 0), None), ubnew=b["ub"] != a["ub"] or any(r["h"] != " " for r in stall),
                     rootsecs=rt[-1]["t"] if rt else None, first=c(rt[-1]["lb"], at(n0)) if rt else None, pre=c(at(n0 * .6), at(n0)), post=c(at(k["n"] if k else n0), at(n0 * 1.6)) if nmax >= 1.6 * n0 else None, jump=c(a["lb"], (k or R[j])["lb"]))
            EV.append(e); PR[p]["ev"].append(n0); i = j
        i += 1
json.dump(dict(ev=EV, pr=PR), open(D / "fold2.json", "w")); O = [f"# 畳みの前後 (公開ログ {len(B_)} 問、畳み {len(EV)} 回)", ""]; W = [("20〜499", 20, 500), ("500〜699", 500, 700), ("700〜3999", 700, 4000), ("4000〜4999", 4000, 5000), ("5000〜29999", 5000, 30000), ("30000〜39999", 30000, 40000), ("40000〜", 40000, 1e18)]
O += ["| 節の範囲 | 回数 | 節が止まったまま続く行がある | その行数 (中央) | 止まった間の秒 ÷ 根の秒 (中央) | 止まった間に下界が上がった | 上がり (残りの %、中央 / 平均) | 新しい解が出た | 反復 (畳みの行まで 1 節 → 畳みの区間の 1 節) の比 (中央) | 分数の列 後/前 (中央) |", "|---|---|---|---|---|---|---|---|---|---|"]
for nm, lo, hi in W:
    E = [e for e in EV if lo <= e["n"] < hi]; S = [e for e in E if e["stall_rows"]]; G = [e["lb_stall"] for e in S if e["lb_stall"] is not None]
    if not E: continue
    rr = [((e["it1"] - e["it0"]) / e["dn"]) / e["ipn0"] for e in E if None not in (e["it0"], e["it1"], e["dn"], e["ipn0"]) and e["dn"] and e["ipn0"]]
    O.append(f"| {nm} | {len(E)} | {len(S)} | {med([e['stall_rows'] for e in S]):.0f} | {med([e['stall_secs'] / max(e['rootsecs'], .01) for e in S if e['rootsecs']]):.2f} | {sum(g > 1e-6 for g in G)} | {med(G):.2f} / {st.mean(G) if G else 0:.2f} | {sum(e['ubnew'] for e in E)} | {med(rr):.2f} | {med([e['frac1'] / max(e['frac0'], 1) for e in E if e['frac0'] is not None and e['frac1'] is not None]):.1f} |")
O += ["", "畳みの区間全体の上がり (残りの %) と、前 (0.6N〜N 節) と後 (次の行〜1.6N 節) の上がり", "", "| 節の範囲 | n | 畳みの区間 (中央 / 平均) | 前 | 後 | 後 > 前 / 後 < 前 |", "|---|---|---|---|---|---|"]
for nm, lo, hi in W:
    E = [e for e in EV if lo <= e["n"] < hi and None not in (e["pre"], e["post"], e["jump"])]; f = lambda k: f"{med([e[k] for e in E]):.2f} / {st.mean([e[k] for e in E]):.2f}"
    if E: O.append(f"| {nm} | {len(E)} | {f('jump')} | {f('pre')} | {f('post')} | {sum(e['post'] > e['pre'] + 1e-6 for e in E)} / {sum(e['post'] < e['pre'] - 1e-6 for e in E)} |")
O += ["", "最初の畳み (その問題で 400 節以上の最初のもの) で、節と反復の累計のどちらがそろうか (log10 の四分位の幅)", ""]; F = {}
for e in EV:
    if e["n"] >= 400: F.setdefault(e["p"], e)
for k, nm in (("n", "節"), ("it0", "反復の累計"), ("secs_before", "秒")):
    v = [math.log10(e[k]) for e in F.values() if e[k]]; q = st.quantiles(v, n=4); O.append(f"- {nm}: 中央 {10 ** q[1]:.3g}、四分位 {10 ** q[0]:.3g}〜{10 ** q[2]:.3g} (幅 {q[2] - q[0]:.2f} 桁)、n {len(v)}")
O += ["", "| 木が届いた所 | 範囲 | 畳みあり: 問 / 解けた / 節の中央 | 畳みなし: 問 / 解けた / 節の中央 |", "|---|---|---|---|"]
for lo, hi, mn in ((500, 700, 700), (4000, 5000, 5000), (30000, 40000, 40000)):
    c = {True: [], False: []}
    for p, r in PR.items():
        if r["n"] > mn: c[any(lo <= n < hi for n in r["ev"])].append(r)
    O.append(f"| {mn} 節超 | {lo}〜{hi} | " + " | ".join(f"{len(c[h])} / {sum(r['solved'] for r in c[h])} / {med([r['n'] for r in c[h]]):.0f}" for h in (True, False)) + " |")
(D / "fold2.md").write_text("\n".join(O) + "\n"); print("\n".join(O))
