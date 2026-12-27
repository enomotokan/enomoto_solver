"""python3 tab_rank2.py {1|4} : RANKDIAG の全部の組の τ (擬似費用/推論の数/推論などの和) を、問題 × 並びごとに既定 | t なしで並べる (g 伸び、c 閉じた側も数える)。秒も付ける"""
import gzip, json, sys
th = sys.argv[1]
T = {(r["problem"], r["tag"].split("_")[1]): r["result"] for r in map(json.loads, open(f"res_rank{th}.jsonl"))}
for p in ["neos-911970", "30n20b8", "roll3000", "rout", "misc07", "neos5", "mushroom-best"]:
    for o in ["", "_q1", "_q2"]:
        row = [p + o]
        for a in ["def", "not"]:
            f = f"logs_rank/rank_{a}_t{th}_{p}{o}_s1{'' if th == '1' else '_t' + th}_ours.log.gz"
            L = [json.loads(l.split("RANKDIAG ", 1)[1]) for l in gzip.open(f, "rt") if "RANKDIAG {" in l]
            s = [f"{T[p + o, a].get('time', 0):.0f}秒 {T[p + o, a]['status']} r{sum(x['r'] * x['nodes'] for x in L) / max(1, sum(x['nodes'] for x in L)):.2f}"]
            for t in "gc":
                v = [x[t][2] for x in L if x[t][2]]; n = sum(x[0] for x in v)
                s.append(f"{t} n{n} " + ("/".join(f"{sum(x[k] for x in v) / n:+.2f}" for k in (1, 2, 3)) if n else "-"))
            row.append(" ".join(s))
        print(" | ".join(row))
