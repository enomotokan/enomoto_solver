"""res*.jsonl を集計する: python summ.py [ファイル ...] (既定は res.jsonl)。段ごとに解がある問題の数 (2 ソルバー × 1T・4T) と、片方だけが解を持つ問題の一覧。
段 (README の 1 節):
- A 前処理の終わり: ours は presolve_end の時点で、主の暫定解・PRECHAIN の解 (chain_first)・前処理の LCG の解 (prelcg_sol) のどれかがある。
  HiGHS は前処理で解けた (表の前に解がある) ときだけ。
- B 根の LP の終わり: ours は root_lp の時点で同じ。HiGHS は根の LP の前に走る出どころ (J・l・p・u・z・P・X) の解がある。
- C 根の終わり (木の入口): ours は root_heur_end (根の発見法の後。2 回目から) の時点で同じ。1 回目 (印がない) は root_end。
  HiGHS は Expl. = 0 の解の行がある。2 回目は参考に C0 (ours の root_end、根の切除のループの終わり・根の発見法の前) も出す。
- 成分分解した ours の組 (compsplit の印) は段がないので表から除き、別に挙げる (README 8 節)。
段に来る前に終わった (前処理・根で解けた) ときは、終わりの結果で数える。120 秒で段に来なかったときは、それまでに見つけた解で数え、
「段に来ず」として別に数える。"""
import json, sys, collections
from pathlib import Path
FS = sys.argv[1:] or [str(Path(__file__).with_name("res.jsonl"))]
R = {}
for F in FS:
    for l in open(F):
        if l.strip():
            r = json.loads(l); R[(r["problem"], r["arm"])] = r
PRE = set("JlpuzPX")
def ours(r):
    ph, incs = r.get("phases", {}), r.get("incs", [])
    found = [t for t, _ in incs] + [ph[k][0] for k in ("chain_first", "prelcg_sol") if k in ph]
    res = r.get("result") or {}
    fin = res.get("objective") is not None or bool(incs)
    out, miss = {}, {}
    ck = "root_heur_end" if r.get("killed") != "root_end" else "root_end"
    for st, k in (("A", "presolve_end"), ("B", "root_lp"), ("C0", "root_end"), ("C", ck)):
        if k in ph:
            t, z = ph[k]
            out[st] = z != float("inf") or any(x <= t for x in found)
        elif r.get("killed") == "wall" or (res.get("status") == "time_limit"):
            out[st] = bool(found); miss[st] = True
        else:  # 段の前に終わった
            out[st] = fin
    return out, miss
def highs(r):
    sols, res = r.get("sols", []), r.get("result") or {}
    has = res.get("primal_solution_status") == 2
    miss = {}
    if not sols and has:  # 表の前に解けた (前処理など)
        return {"A": True, "B": True, "C0": True, "C": True}, miss
    to = res.get("status") in (None, "Time limit reached") and not any(s["expl"] > 0 for s in sols)
    if to: miss["C"] = True
    c = any(s["expl"] == 0 for s in sols)
    if to: miss["C0"] = True
    return {"A": False, "B": any(s["src"] in PRE and s["expl"] == 0 for s in sols), "C0": c, "C": c}, miss
probs = sorted({p for p, _ in R})
tab = collections.Counter(); miss_n = collections.Counter(); n = collections.Counter(); only = collections.defaultdict(list); comp = collections.defaultdict(list)
V2 = any(r.get("killed") == "root_heur_end" for r in R.values())
for p in probs:
    for th in (1, 4):
        o, h = R.get((p, f"ours_t{th}")), R.get((p, f"highs_t{th}"))
        if not o or not h: continue
        if "compsplit" in o.get("phases", {}):
            incs = o.get("incs", [])
            comp[th].append((p, o["phases"]["compsplit"][0], incs[0][0] if incs else None, highs(h)[0]["C"]))
            continue
        (so, mo), (sh, mh) = ours(o), highs(h)
        n[th] += 1
        for st in ("A", "B", "C0", "C"):
            tab[("ours", th, st)] += so[st]; tab[("highs", th, st)] += sh[st]
            miss_n[("ours", th, st)] += st in mo; miss_n[("highs", th, st)] += st in mh
        if so["C"] != sh["C"]:
            srcs = "".join(sorted({s["src"] for s in h.get("sols", []) if s["expl"] == 0}))
            first_h = min((s["t"] for s in h.get("sols", []) if s["expl"] == 0), default=None)
            only[th].append((p, "ours" if so["C"] else "highs", srcs, first_h, so, sh))
print(f"組 (問題 × スレッド): 1T {n[1]}、4T {n[4]}")
print("| 段 | ours 1T | HiGHS 1T | ours 4T | HiGHS 4T |\n|---|---|---|---|---|")
for st, name in (("A", "前処理の終わり"), ("B", "根の LP の終わり")) + ((("C0", "根の切除の終わり (発見法の前、参考)"),) if V2 else ()) + (("C", "根の終わり (木の入口)"),):
    cell = lambda s, th: f"{tab[(s, th, st)]}" + (f" (段に来ず {miss_n[(s, th, st)]})" if miss_n[(s, th, st)] else "")
    print(f"| {name} | {cell('ours', 1)} | {cell('highs', 1)} | {cell('ours', 4)} | {cell('highs', 4)} |")
for th in (1, 4):
    print(f"\n{th}T で根の終わりに片方だけ解がある問題 ({len(only[th])}):")
    for p, who, srcs, fh, so, sh in sorted(only[th], key=lambda x: (x[1], x[0])):
        print(f"- {p}: {who} だけ" + (f" (HiGHS の出どころ {srcs}、最初 {fh}s)" if who == "highs" else "")
              + f"  ours A{int(so['A'])}B{int(so['B'])} / HiGHS B{int(sh['B'])}")
for th in (1, 4):
    if comp[th]:
        print(f"\n{th}T で成分分解した ours の組 ({len(comp[th])}、表の外): " + "、".join(
            f"{p} (分解 {t:.1f}s、最初の解 {'-' if f is None else f'{f:.1f}s'}、HiGHS の C {'あり' if hc else 'なし'})" for p, t, f, hc in sorted(comp[th])))
