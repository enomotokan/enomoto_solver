"""結果の一覧: python3 show.py res.jsonl [...]"""
import json, sys
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)):
        x = r["result"]; print(r["problem"], f"t{r['threads']} s{r['seed']} p{r.get('perm', 0)}", r["arm"], x["status"], x["nodes"], round(x["time"] or 0, 1), "解", x["objective"], "根の下界", x["root_bound"], "最初の解", x["first_solution_time"] and round(x["first_solution_time"], 1))
