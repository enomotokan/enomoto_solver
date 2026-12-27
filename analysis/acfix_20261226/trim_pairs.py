"""python3 trim_pairs.py res.jsonl ログの置き場: 腕 (def・not) がそろっていない (問題, 種, スレッド数) の行と、そのログを消す (計時を途中で切った後に使う)"""
import collections, json, os, sys
R = [json.loads(l) for l in open(sys.argv[1])] if os.path.exists(sys.argv[1]) else []
c = collections.defaultdict(set)
for r in R: c[r["problem"], r["seed"], r["threads"]].add(r["tag"])
K = [r for r in R if len(c[r["problem"], r["seed"], r["threads"]]) == 2]
for r in R:
    if r in K: continue
    t = r["threads"]; f = f"{sys.argv[2]}/{r['tag']}_{r['problem']}_s{r['seed']}{'' if t == 1 else f'_t{t}'}_ours.log.gz"
    print("消す", f); os.path.exists(f) and os.remove(f)
open(sys.argv[1], "w").writelines(json.dumps(r) + "\n" for r in K); print("残り", len(K), "行")
