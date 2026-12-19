"""MIPLIB 240 の段 (大 M の行のある 101 問、def と ce) の集計: python analysis/bigm_20261209/summ_240.py [結果...] → Markdown を標準出力へ
- 既定の結果: analysis/bigm_20261209/res_240_*.jsonl (分担 0〜5、分担 0 は 0a・0b に分けた)
- 組 = 同じ (問題, スレッド, 種) の def と ce。両腕そろった組だけを比べる。
- 答えの確かめ: 両腕 optimal の目的値の食い違い、一方の界が他方の最適値・既知の最適値 (scripts/miplib2017-v31.solu) を越える例、
  実行不能の判定の食い違い、crash・killed。
- 解けた数と、時間のシフト幾何平均 (時間切れ・crash は上限、shift 10)。
- 節の本数: ce の診断 `MIP: BIGMCYC e: final clauses N ... stopped S at ...`。順序の型でない 75 問は 0 本のはず。
- supportcase33 型: ce の根の界が def より悪く、かつ e が止めていない (stopped 0) 組。"""
import glob, json, math, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
files = sys.argv[1:] or sorted(glob.glob(str(D / "res_240_*.jsonl")))
R = {}
for f in files:
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            R[(r["problem"], r["cfg"], r["seed"])] = r  # 同じ回が二度あれば後のもの (やり直し)
SOLU = {}
for l in open(WT / "scripts" / "miplib2017-v31.solu"):
    t = l.split()
    if len(t) >= 2 and t[0] in ("=opt=", "=best="):
        SOLU[t[1]] = (t[0], float(t[2]))
    elif len(t) >= 2 and t[0] == "=inf=":
        SOLU[t[1]] = ("=inf=", None)
PREC = set()
for l in open(D / "scan.jsonl_0"):
    r = json.loads(l)
    if "miplib240" in r.get("sets", []) and "error" not in r and r.get("prec_bnd", 0) + r.get("prec_unb", 0) > 0:
        PREC.add(r["problem"])
TL = 600.0
def tol(a):
    return 1e-6 * max(1.0, abs(a))
def bc(r):
    L = r["result"].get("lcg", {}).get("lines", [])
    b = [x for x in L if "BIGMCYC e: final" in x]
    if not b:
        return None
    m = re.search(r"clauses (\d+), rounds (\d+) \(with clauses (\d+)\), clauses chosen (\d+) of (\d+).*share ([-0-9.]+),.*stopped (no|root loop|root end \(no progress\)|tree) at", b[-1])
    return dict(clauses=int(m[1]), rounds=int(m[2]), rw=int(m[3]), chosen=int(m[4]), call=int(m[5]),
                share=m[6], stopped=["no", "root loop", "root end (no progress)", "tree"].index(m[7])) if m else None
def t_of(r):
    s = r["result"]["status"]
    return min(r["result"].get("time") or TL, TL) if s in ("optimal", "infeasible") else TL
def solved(r):
    return r["result"]["status"] in ("optimal", "infeasible")
def sgm(ts, sh=10.0):
    return math.exp(sum(math.log(t + sh) for t in ts) / len(ts)) - sh if ts else float("nan")
pairs = defaultdict(dict)
for (p, cfg, s), r in R.items():
    arm, th = cfg.split("_t")
    pairs[(p, int(th), s)][arm] = r
full = {k: v for k, v in pairs.items() if "def" in v and "ce" in v}
half = {k: v for k, v in pairs.items() if k not in full}
print("# MIPLIB 240 の段: 大 M の行のある 101 問、def と ce\n")
print(f"- 結果のファイル: {', '.join(Path(f).name for f in files)}")
print(f"- 回: {len(R)}、両腕そろった組: {len(full)}、片腕だけの組: {len(half)}")
probs = {k[0] for k in full}
print(f"- 問題: {len(probs)} (順序の型 {len(probs & PREC)}、それ以外 {len(probs - PREC)})")
cpu = defaultdict(int); commits = defaultdict(int)
for r in R.values():
    cpu[r.get("cpu", "?")] += 1; commits[r.get("commit", "?")] += 1
print(f"- 版 (commit 欄): " + "、".join(f"{c} {n} 回" for c, n in sorted(commits.items())))
print(f"- 台: " + "、".join(f"{c} {n} 回" for c, n in sorted(cpu.items())) + "\n")

# 答えの確かめ
print("## 答えの確かめ\n")
bad = []
crash = [(k, r["result"]["status"]) for k, r in R.items() if r["result"]["status"] not in ("optimal", "infeasible", "time_limit")]
for (p, th, s), v in sorted(full.items()):
    a, b = v["def"]["result"], v["ce"]["result"]
    ref = SOLU.get(p)
    for nm, x in (("def", a), ("ce", b)):
        if ref and ref[0] == "=inf=" and x["status"] == "optimal":
            bad.append(f"{p} {th}T 種 {s}: {nm} が optimal、既知は実行不能")
        if ref and ref[0] != "=inf=" and x["status"] == "infeasible":
            bad.append(f"{p} {th}T 種 {s}: {nm} が infeasible、既知は {ref[1]}")
        if ref and ref[0] == "=opt=" and x["status"] == "optimal" and abs(x["objective"] - ref[1]) > max(1e-4 * max(1, abs(ref[1])), 1e-6):
            bad.append(f"{p} {th}T 種 {s}: {nm} の最適値 {x['objective']} が既知 {ref[1]} と違う")
        if ref and ref[0] == "=opt=" and x.get("bound") is not None and x["status"] == "time_limit":
            # 最小化に直した形で、界が既知の最適値を越えたら誤り
            sg = 1.0 if (x.get("objective") is None or x["objective"] >= x["bound"] - tol(x["bound"])) else -1.0
            if sg * (x["bound"] - ref[1]) > max(1e-4 * max(1, abs(ref[1])), 1e-6):
                bad.append(f"{p} {th}T 種 {s}: {nm} の界 {x['bound']} が既知の最適値 {ref[1]} を越える")
    if a["status"] == "optimal" and b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > max(1e-4 * max(1, abs(a["objective"])), 1e-6):
        bad.append(f"{p} {th}T 種 {s}: 最適値が違う def {a['objective']} / ce {b['objective']}")
    if {a["status"], b["status"]} == {"optimal", "infeasible"}:
        bad.append(f"{p} {th}T 種 {s}: 実行不能の判定が違う def {a['status']} / ce {b['status']}")
    for x, y, nm in ((a, b, "def"), (b, a, "ce")):
        if x["status"] == "optimal" and y["status"] == "time_limit" and y.get("bound") is not None:
            sg = 1.0 if y["objective"] is None or y["objective"] >= y["bound"] - tol(y["bound"]) else -1.0
            if sg * (y["bound"] - x["objective"]) > max(1e-4 * max(1, abs(x["objective"])), 1e-6):
                bad.append(f"{p} {th}T 種 {s}: {nm} の最適値 {x['objective']} を他方の界 {y['bound']} が越える")
print(f"- 食い違い・誤答: {len(bad)} 件")
for x in bad:
    print(f"  - {x}")
print(f"- crash・killed など: {len(crash)} 回")
for k, st in crash:
    print(f"  - {k}: {st}")
print()

# 解けた数・時間
print("## 解けた数と時間 (シフト幾何平均、時間切れは 600 秒、shift 10)\n")
print("| 群 | 組 | 解けた (def / ce) | 時間 (def / ce) | 比 ce/def | 片方だけ解けた (def だけ / ce だけ) |")
print("|---|---|---|---|---|---|")
def row(name, ks):
    if not ks:
        return
    sd = sum(solved(full[k]["def"]) for k in ks); sc = sum(solved(full[k]["ce"]) for k in ks)
    td = sgm([t_of(full[k]["def"]) for k in ks]); tc = sgm([t_of(full[k]["ce"]) for k in ks])
    od = sum(1 for k in ks if solved(full[k]["def"]) and not solved(full[k]["ce"]))
    oc = sum(1 for k in ks if solved(full[k]["ce"]) and not solved(full[k]["def"]))
    print(f"| {name} | {len(ks)} | {sd} / {sc} | {td:.1f} / {tc:.1f} | {tc / td:.3f} | {od} / {oc} |")
K = sorted(full)
for th in (1, 4):
    row(f"{th}T 全部", [k for k in K if k[1] == th])
    row(f"{th}T 順序の型", [k for k in K if k[1] == th and k[0] in PREC])
    row(f"{th}T それ以外", [k for k in K if k[1] == th and k[0] not in PREC])
    row(f"{th}T 節が 1 本以上", [k for k in K if k[1] == th and (bc(full[k]["ce"]) or {}).get("clauses", 0) > 0])
    row(f"{th}T 両腕とも 10 秒以上か片方が解けない", [k for k in K if k[1] == th and max(t_of(full[k]["def"]), t_of(full[k]["ce"])) >= 10])
print()

# 節の本数
print("## 節の本数 (ce の診断)\n")
nz = defaultdict(set); nodiag = []
for k in K:
    b = bc(full[k]["ce"])
    if b is None:
        nodiag.append(k); continue
    nz[k[0] in PREC].add((k[0], b["clauses"] > 0))
np_with = sorted({p for p, z in nz[False] if z})
print(f"- 順序の型でない問題で節が 1 本以上: {len(np_with)} 問 {np_with}")
print(f"- 順序の型で節が 0 本: {sorted({p for p, z in nz[True] if not z} - {p for p, z in nz[True] if z})}")
print(f"- 診断の行が取れなかった ce の回: {len(nodiag)} {nodiag[:10]}\n")

# 順序の型の問題ごと
print("## 順序の型の問題ごと (組ごとの状態・時間・暫定解・界)\n")
print("止め: 0 = 止めない、1 = 根のカットの回で、2 = 根の終わりに進みなしで、3 = 木で\n")
print("| 問題 | T | 種 | def | ce | 節 (選ばれた/全カット) | 割合 | 止め | 根の界 def / ce |")
print("|---|---|---|---|---|---|---|---|---|")
def st(x):
    r = x["result"]
    if r["status"] in ("optimal", "infeasible"):
        return f"{r['status'][:3]} {r['time']:.1f}s"
    return f"{r['status'][:4]} z {r.get('objective')} b {r.get('bound')}"
def g(v):
    return "-" if v is None else f"{v:.6g}"
for k in K:
    if k[0] not in PREC:
        continue
    v = full[k]; b = bc(v["ce"]) or {}
    print(f"| {k[0]} | {k[1]} | {k[2]} | {st(v['def'])} | {st(v['ce'])} | {b.get('clauses', '-')} ({b.get('chosen', '-')}/{b.get('call', '-')}) | "
          f"{b.get('share', '-')} | {b.get('stopped', '-')} | {g(v['def']['result'].get('root_bound'))} / {g(v['ce']['result'].get('root_bound'))} |")
print()

# supportcase33 型
print("## supportcase33 型 (ce の根の界が def より悪く、e が止めていない組)\n")
sc33 = []
for k in K:
    v = full[k]; b = bc(v["ce"])
    if not b or b["clauses"] == 0:
        continue
    a, c = v["def"]["result"], v["ce"]["result"]
    ra, rc = a.get("root_bound"), c.get("root_bound")
    if ra is None or rc is None:
        continue
    z = a.get("objective") if a.get("objective") is not None else c.get("objective")
    sg = 1.0 if (z is None or z >= ra - tol(ra)) else -1.0  # 最小化なら +1
    gap = sg * (ra - rc)  # 正なら ce の根の界が悪い
    if gap > tol(ra) and b["stopped"] == 0:
        sc33.append((k, ra, rc, gap / max(1.0, abs(z - ra)) if z is not None else float("nan"), b))
print(f"- 該当: {len(sc33)} 組 ({len({k[0] for k, *_ in sc33})} 問)\n")
print("| 問題 | T | 種 | 根の界 def | 根の界 ce | 差 / (暫定解と def の根の界の差) | 割合 | 節 (選ばれた) |")
print("|---|---|---|---|---|---|---|---|")
for k, ra, rc, rel, b in sc33:
    print(f"| {k[0]} | {k[1]} | {k[2]} | {ra:.6g} | {rc:.6g} | {rel:.3f} | {b['share']} | {b['clauses']} ({b['chosen']}) |")
