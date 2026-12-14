"""pre.py の結果を集計する: python analysis/earlyheur_20261213/pre_summ.py [ファイル ...] (既定は res_pre_s*.jsonl)
段 (analysis/presolinc_20261212/summ.py の ours と同じ定め方): A 前処理の終わり (presolve_end)、B 根の LP の終わり (root_lp)、
C0 根の切除の終わり (root_end)、C 根の終わり (root_heur_end)。その時点で主の暫定解 (MIP-INC)・PRECHAIN の解 (chain_first)・
前処理の LCG の解 (prelcg_sol) のどれかがあれば「解あり」。段に来る前に終わったら終わりの結果で数え、120 秒で段に来なかったら
それまでの解で数えて「段に来ず」に入れる。EARLYHEUR の行から、根の LP の前に解を出した問題と出どころ・秒を挙げる。"""
import json, sys, glob, collections
from pathlib import Path
D = Path(__file__).resolve().parent
FS = sys.argv[1:] or sorted(glob.glob(str(D / "res_pre_s*.jsonl")))
R = {}
for F in FS:
    for l in open(F):
        if l.strip():
            r = json.loads(l); R[(r["problem"], r["arm"])] = r


def stages(r):
    ph, incs = r.get("phases", {}), r.get("incs", [])
    found = [t for t, _ in incs] + [ph[k][0] for k in ("chain_first", "prelcg_sol") if k in ph]
    res = r.get("result") or {}
    fin = res.get("objective") is not None or bool(incs)
    out, miss = {}, {}
    for st, k in (("A", "presolve_end"), ("B", "root_lp"), ("C0", "root_end"), ("C", "root_heur_end")):
        if k in ph:
            t, z = ph[k]
            out[st] = z != float("inf") or any(x <= t for x in found)
        elif r.get("killed") == "wall" or res.get("status") == "time_limit":
            out[st] = bool(found); miss[st] = True
        else:
            out[st] = fin
    return out, miss


probs = sorted({p for p, _ in R})
print("問題", len(probs), "行", len(R), "版", sorted({r.get("commit") for r in R.values()}), "機械", sorted({r.get("cpu") for r in R.values()}))
print("| 段 | def 1T | eh 1T | def 4T | eh 4T |")
print("|---|---|---|---|---|")
tab, miss_n, n = collections.Counter(), collections.Counter(), collections.Counter()
S = {}
for p in probs:
    for a in ("def_t1", "eh_t1", "def_t4", "eh_t4"):
        r = R.get((p, a))
        if not r: continue
        if "compsplit" in r.get("phases", {}): continue
        s, m = stages(r); S[(p, a)] = s; n[a] += 1
        for st in s:
            tab[(st, a)] += s[st]; miss_n[(st, a)] += st in m
for st, name in (("A", "A 前処理の終わり"), ("B", "B 根の LP の終わり"), ("C0", "C0 根の切除の終わり"), ("C", "C 根の終わり")):
    cells = []
    for a in ("def_t1", "eh_t1", "def_t4", "eh_t4"):
        c = f"{tab[(st, a)]}"
        if miss_n[(st, a)]: c += f" (段に来ず {miss_n[(st, a)]})"
        cells.append(c)
    print(f"| {name} | " + " | ".join(cells) + " |")
print("問題の数", dict(n))
for th in ("1", "4"):
    for st in ("B", "C"):
        gain = [p for p in probs if S.get((p, f"eh_t{th}"), {}).get(st) and not S.get((p, f"def_t{th}"), {}).get(st)]
        lose = [p for p in probs if S.get((p, f"def_t{th}"), {}).get(st) and not S.get((p, f"eh_t{th}"), {}).get(st)]
        print(f"{th}T 段 {st}: eh だけ {len(gain)} {gain} / def だけ {len(lose)} {lose}")
print("EARLYHEUR が解を出した組 (問題, 腕, 行):")
for (p, a), r in sorted(R.items()):
    for l in r.get("early", []):
        if "found none" not in l:
            print(" ", p, a, l[:200])
secs = [float(l.split(" secs ")[1].split()[0]) for r in R.values() for l in r.get("early", []) if " secs " in l]
if secs:
    secs.sort()
    print("EARLYHEUR の秒: 回数", len(secs), "中央", secs[len(secs) // 2], "最大", secs[-1], "和", round(sum(secs), 2))
