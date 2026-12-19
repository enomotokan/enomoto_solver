"""HiGHS の前処理の規則を 1 つずつ切り、前処理の後の LP の値がどれだけ落ちるかを見る (analysis/lpstrong_20261218 の段 1 の 4)。
使い方 (リポジトリの根から): PYTHONPATH=<highspy 1.16.1> python3 analysis/lpstrong_20261218/hscan.py 問題 [...]
  → OUT (既定 hscan.jsonl) に 1 問 1 行 (同じ問題は飛ばす)。
腕: 既定 (all)、lifting for probing を入れる (lift0)、規則 k を切る (off<k>)、切れる規則を全部切る (offall、残るのは規則番号のない係数の強化・CG 強化・implied integer など)、
規則 k だけを入れる (only<k>、ほかの切れる規則は切る)、probing と enumeration を両方切る (off15_16、clique の正規化・まとめ・VLB の集約も止まる)。
規則の番号は survey_highs.md の 1 節。closed = (v - raw) / (opt - raw)。1 スレッド、各段 TL 秒 (既定 300)。"""
import json, os, sys, time
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = float(os.environ.get("TL", "300"))
OUT = D / os.environ.get("OUT", "hscan.jsonl")
# ARMS=all,offall,off15,... で回す腕を絞る (大きい問題用。未指定なら全部)
ARMS = set(os.environ["ARMS"].split(",")) if os.environ.get("ARMS") else None
# MIP で LP を締めうる規則 (survey_highs.md の 3 節で ◎・○・△ のもの) と、その他の縮小
RULES = {5: "DominatedCol", 9: "DoubletonEq", 12: "Aggregator", 13: "Parallel", 14: "Sparsify", 15: "Probing",
         16: "Enumeration", 17: "DualFixing", 19: "ColStuffing", 20: "DualFixProbing", 22: "FourierMotzkin", 23: "WeakDomCol"}
OFFALL = sum(1 << k for k in RULES)


def lp_after(mps, off, extra=None):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", TL)
    h.setOptionValue("presolve_rule_off", off)
    for k, v in (extra or {}).items():
        h.setOptionValue(k, v)
    h.readModel(str(mps)); t0 = time.time(); h.presolve(); q = h.getPresolvedLp(); tp = time.time() - t0
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); g.setOptionValue("presolve", "off")
    g.setOptionValue("time_limit", TL); g.passModel(q)
    n = q.num_col_
    if n:
        g.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    g.run()
    v = g.getInfo().objective_function_value
    # measure.py の highs と同じ扱い: 元が最大化で前処理の後が最小化なら向きをそろえる
    if h.getLp().sense_ == highspy.ObjSense.kMaximize and q.sense_ != highspy.ObjSense.kMaximize:
        v = -v
    return {"v": v, "st": g.modelStatusToString(g.getModelStatus()), "s": round(tp, 1), "rc": [q.num_row_, q.num_col_]}


def main(probs):
    done = set()
    if OUT.exists():
        done = {json.loads(l)["problem"] for l in open(OUT)}
    for p in probs:
        if p in done:
            continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        r = {"problem": p, "arms": {}}
        specs = [("all", 0, None), ("lift0", 0, {"mip_lifting_for_probing": 0})]
        specs += [(f"off{k}", 1 << k, None) for k in RULES]
        specs.append(("offall", OFFALL, None))
        # 1 つずつ切っても落ちないとき (同じ締めを別の規則も出すとき) のために、その規則だけを入れる腕と、probing と enumeration を両方切る腕
        specs += [(f"only{k}", OFFALL & ~(1 << k), None) for k in RULES]
        specs.append(("off15_16", (1 << 15) | (1 << 16), None))
        for name, off, extra in specs:
            if ARMS is None or name in ARMS:
                r["arms"][name] = lp_after(mps, off, extra)
        with open(OUT, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(p, {a: round(x["v"], 6) for a, x in r["arms"].items()}, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
