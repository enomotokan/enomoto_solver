"""作業表: 既定 (def) と bal を続けて回す。jobs_bal = 選び方が変わる問題 (種 1〜3)、jobs_same = cond に届くが変わらないはずの問題 (種 1、道筋の一致を見る)"""
import json, re
st = {}
for f in ("res_a.jsonl", "res_b.jsonl"):
    for l in open(f):
        d = json.loads(l)
        if d["tag"] == "st" and d["seed"] == 1:
            st[d["problem"]] = [(int(m[2]), int(m[1])) for v in d["vb"] if (m := re.search(r"static fixed (\d+), .* new (\d+)", v))]
ch = [p for p, v in st.items() if any(0 < n <= a for n, a in v)]; same = [p for p in st if p not in ch]
sh = lambda P, S, tl: [[p, s, tl, t, {"THREADS": 1, **({"ENOMOTO_MIP_ORBPP": "bal"} if t == "bal" else {})}] for s in S for i, p in enumerate(P) for t in ("def", "bal")[::1 if (i + s) % 2 else -1]]
json.dump(sh(ch, (1, 2, 3), 60), open("jobs_bal.json", "w")); json.dump(sh(same, (1,), 20), open("jobs_same.json", "w"))
print(len(ch), ch, "\n", len(same), same)
