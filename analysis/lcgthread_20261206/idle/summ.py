"""集計: python analysis/lcgthread_20261206/idle/summ.py [res_s0.jsonl] → 標準出力。
- 組 guard (pset2 の見張り 19 問、60 秒) と nine (段 2 の 9 問、300 秒) を分けて、def・ef・efi の解けた数と、
  ずらし 10 秒の幾何平均比 (問題ごとに種の平均の log の比、問題の間の平均と 95% 区間) を ef / def・efi / def・efi / ef で出す。
- 1.3 倍超の差の問題 (efi / def か efi / ef): 種ごとの秒と、efi の LCG の秒・根の段で休んだ秒・役の入れ替え (木へ・LCG へ)・閉じた時刻。
- 誤答: 既知の値 (analysis/candp2_20261203/solu.json にあれば) との不一致、同じ (問題, 種) の腕の間の最適値の不一致・最適と実行不能の衝突。"""
import collections, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_s0.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["set"], r["cfg"], r["seed"])] = r
SOLU = json.loads((WT / "analysis" / "candp2_20261203" / "solu.json").read_text())
ARMS = ["def_t4", "ef_t4", "efi_t4"]
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= r["tl"] + 1e-6
def t(r): return min(r["result"]["time"], r["tl"]) if solved(r) else r["tl"]
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
keys = sorted({(p, g, s) for (p, g, c, s) in R if all((p, g, a, s) in R for a in ARMS)})
print(f"行 {len(R)}、組 {len(keys)}、状態 {dict(collections.Counter(st(r) for r in R.values()))}\n")
bad = []
for p, g, s in keys:
    rs = [R[(p, g, a, s)] for a in ARMS]
    opt = [(x["cfg"], x["result"].get("objective")) for x in rs if st(x) == "optimal" and x["result"].get("objective") is not None]
    if any(not same(o, opt[0][1]) for _, o in opt): bad.append(f"{p} 種{s}: {opt}")
    if {"optimal", "infeasible"} <= {st(x) for x in rs}: bad.append(f"{p} 種{s}: {[st(x) for x in rs]}")
    so = SOLU.get(p)
    for x in rs:
        ox = x["result"].get("objective")
        if so and so.get("kind") == "opt" and st(x) == "optimal" and ox is not None and not same(ox, so["value"]): bad.append(f"{p} {x['cfg']} 種{s}: {ox} 対 既知 {so['value']}")
        if so and so.get("kind") == "inf" and st(x) == "optimal": bad.append(f"{p} {x['cfg']} 種{s}: optimal 対 既知 実行不能")
def ratio(ks, a, b, R_):
    byp = collections.defaultdict(list)
    for p, s in ks: byp[p].append(s)
    logs = {p: sum(math.log((t(R_((p, a, s))) + 10) / (t(R_((p, b, s))) + 10)) for s in ss) / len(ss) for p, ss in byp.items()}
    v = list(logs.values()); n = len(v); m = sum(v) / n; sd = (sum((x - m) ** 2 for x in v) / (n - 1)) ** 0.5; h = 1.96 * sd / n ** 0.5
    return logs, byp, f"{math.exp(m):.3f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}]"
for lab, sn in (("guard (pset2 の見張り 19 問、種 1〜3、60 秒)", "guard"), ("nine (段 2 の 9 問、種 1・2、300 秒)", "nine")):
    ks = [(p, s) for p, g, s in keys if g == sn]
    def R_(k, _sn=sn): return R[(k[0], _sn, k[1], k[2])]
    if not ks: continue
    print(f"## {lab}: 回 {len(ks)}")
    print("- 解けた数: " + "、".join(f"{a[:-3]} {sum(solved(R_((p, a, s))) for p, s in ks)}" for a in ARMS))
    L = {}
    for a, b in (("ef_t4", "def_t4"), ("efi_t4", "def_t4"), ("efi_t4", "ef_t4")):
        L[(a, b)], byp, txt = ratio(ks, a, b, R_)
        print(f"- ずらし 10 秒の幾何平均比 {a[:-3]} / {b[:-3]}: {txt}")
    print()
    big = [p for p in byp if abs(L[("efi_t4", "def_t4")][p]) > math.log(1.3) or abs(L[("efi_t4", "ef_t4")][p]) > math.log(1.3)
           or any(len({solved(R_((p, a, s))) for a in ARMS}) > 1 for s in byp[p])]
    if big:
        print("| 問題 | efi/def | efi/ef | def 秒 (種ごと) | ef 秒 | efi 秒 | efi LCG 秒 / 根で休んだ秒 / 入れ替え (木へ・LCG へ) / 閉じた |")
        print("|---|---:|---:|---|---|---|---|")
        for p in sorted(big, key=lambda q: -L[("efi_t4", "def_t4")][q]):
            fs = lambda c: " ・".join(f"{t(R_((p, c, s))):.1f}" + ("" if solved(R_((p, c, s))) else "未") for s in byp[p])
            th = lambda s: R_((p, "efi_t4", s))["result"].get("thread") or {}
            lt = " ・".join(f"{th(s).get('lcg_secs', 0):.1f}/{th(s).get('root_wait_secs', 0):.1f}/{th(s).get('to_tree', 0)}・{th(s).get('to_lcg', 0)}/{th(s).get('closed_at') or '-'}" for s in byp[p])
            print(f"| {p} | {math.exp(L[('efi_t4', 'def_t4')][p]):.2f} | {math.exp(L[('efi_t4', 'ef_t4')][p]):.2f} | {fs('def_t4')} | {fs('ef_t4')} | {fs('efi_t4')} | {lt} |")
        print()
print(f"誤答・食い違い {len(bad)}: {bad[:10]}")
