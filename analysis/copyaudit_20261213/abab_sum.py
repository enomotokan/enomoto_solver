# abab.sh の結果をまとめる: abab_sum.py <jsonl...>
import sys, json, math, statistics as st
rows = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
by = {}
for r in rows:
    by.setdefault(r["problem"], {}).setdefault(r["wt"], []).append(r["result"])
lr = []
for p, d in by.items():
    a, b = d.get("es_rel240b", []), d.get("es_caF", [])
    ta, tb = [x["time"] for x in a], [x["time"] for x in b]
    key = {(x["status"], x["nodes"], round(x["objective"] or 0, 6)) for x in a + b}
    r = st.median(tb) / st.median(ta)
    lr.append(math.log(r))
    print("%-14s 前 %s  後 %s  比(中央) %.3f  道筋 %s" % (p, " ".join("%.1f" % t for t in ta), " ".join("%.1f" % t for t in tb), r, "同じ" if len(key) == 1 else key))
print("幾何平均 (中央値の比) %.3f, %d 問" % (math.exp(sum(lr) / len(lr)), len(lr)))
