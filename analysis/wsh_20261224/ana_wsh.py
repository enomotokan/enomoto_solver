"""RR2FIX の腕どうしの比べの集計。python3 ana_wsh.py <スレッド数> <腕 b> [<腕 b>...]  (例: 1 WSh WS、4 WShb WS)
- 結果: 1T はここの res_t1_FKBv.jsonl と、../rr2_20261223 の JCST の行 (res_wsh_JCST.jsonl・res_wsh_s45_GGo5.jsonl。札 wsh_{腕}_t{n}、版 1cab956e30)。
  4T はここの res_t4_FKBv.jsonl (種 1・3) と res_t4_s2_JJTM.jsonl (種 2) だけ (0 / WS / WShb、1cab956e30 + diag_cand3_wshb.patch)。
  600 秒で回した行 (mushroom-best・turia) は、300 秒を超えたら時間切れとして数える。
- mushroom-best・neos-4413714-turia は P58 に入っていない (JCST の 8 問から、参考として出す)。
- 選んだ問題: 1T・4T の種 1 の選び (res_sel_FKBv.jsonl のログの `CAND3 ... DIFF`) で判断が分かれた問題 (README)。それ以外は比を 1 と数える。
- 比は (秒 + 10) の相乗平均。組の対数比を問題ごとに平均し、問題で平均する。区間は問題で引き直す bootstrap の 95% (1 万回、種 1)。
- 誤答: 同じ (問題, 種) で optimal の腕どうしの目的値が 1e-6 (相対) より離れたら数える。"""
import json, math, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent
TH = int(sys.argv[1]); ARMS = sys.argv[2:]
P58 = set(json.load(open(D / "p58.json")))
SEL = json.load(open(D / "selected.json"))[f"t{TH}"]
SHOW = ["mik-250-20-75-4", "swath1", "h80x6320d", "mushroom-best", "neos-4413714-turia"]
R = {}
src = ([D / f"res_t{TH}_FKBv.jsonl", D.parent / "rr2_20261223/res_wsh_JCST.jsonl", D.parent / "rr2_20261223/res_wsh_s45_GGo5.jsonl"] if TH == 1
       else [D / "res_t4_FKBv.jsonl", D / "res_t4_s2_JJTM.jsonl"])
for f in src:
    if not f.exists(): continue
    for l in open(f):
        r = json.loads(l)
        tag = r["tag"]
        if not tag.endswith(f"_t{TH}"): continue
        arm = tag[len("wsh_"):-len(f"_t{TH}")]
        x = r["result"]; t = x.get("time") or 1e9
        ok = x.get("status") == "optimal" and t <= 300
        key = (r["problem"], r["seed"])
        R.setdefault(key, {}).setdefault(arm, dict(t=t if ok else 300, ok=ok, n=x.get("nodes"), obj=x.get("objective"), f=f.name))
def boot(v):
    random.seed(1); n = len(v)
    bs = sorted(math.exp(sum(random.choice(v) for _ in range(n)) / n) for _ in range(10000))
    return bs[250], bs[9749]
seeds = sorted({s for _, s in R})
print(f"{TH}T、種 {seeds}、選んだ問題 {len(SEL)}: {', '.join(SEL)}")
bad = [(p, s) for (p, s), A in R.items() if len({round(v['obj'] / max(1.0, abs(v['obj'])), 6) for v in A.values() if v['ok']}) > 1]
print("目的値の食い違い:", bad or "なし")
pairs = [("0", a) for a in ARMS] + ([(ARMS[1], ARMS[0])] if len(ARMS) > 1 else [])
for a, b in pairs:
    per, sol, same = {}, [0, 0], 0
    for p in sorted({p for p, _ in R}):
        for s in seeds:
            S = R.get((p, s), {})
            if a not in S or b not in S: continue
            v = math.log(S[b]["t"] + 10) - math.log(S[a]["t"] + 10)
            if p in SEL:
                per.setdefault(p, []).append(v); sol[0] += S[a]["ok"]; sol[1] += S[b]["ok"]
                same += (S[a]["n"], S[a]["obj"]) == (S[b]["n"], S[b]["obj"])
            elif p in SHOW and p not in P58:
                per.setdefault("(P58 外・参考) " + p, []).append(v)
    sv = {p: sum(x) / len(x) for p, x in per.items() if not p.startswith("(")}
    v = list(sv.values()); lo, hi = boot(v)
    print(f"\n== {b} / {a}: 選んだ問題 {math.exp(sum(v) / len(v)):.3f} [{lo:.3f}, {hi:.3f}] (問題 {len(v)}、組 {sum(len(per[p]) for p in sv)}、道筋が同じ組 {same})、"
          f"58 問に直すと {math.exp(sum(v) / 58):.4f}、解けた {a} {sol[0]} / {b} {sol[1]}")
    for p in sorted(per, key=lambda p: (p.startswith("("), p)):
        x = per[p]; tag = " *" if p in SHOW else ""
        print(f"    {p:30s} {math.exp(sum(x) / len(x)):.3f} (組 {len(x)}){tag}")
print("\n問題ごとの秒・ノード (表示する問題):")
for p in SHOW + [q for q in SEL if q not in SHOW]:
    for s in seeds:
        S = R.get((p, s))
        if S: print(f"  {p:22s} 種 {s}: " + "  ".join(f"{k} {S[k]['t']:.1f}s/{S[k]['n']}" for k in ["0"] + ARMS if k in S))
