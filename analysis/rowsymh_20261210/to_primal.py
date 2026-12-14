"""run2.py の結果の行を、analysis/primalset_20261211/summ.py の形 ({"problem", "cfg", "seed", "tl", "result": {"objective", "first_solution_time", "trace"}}) に直す。
cfg は「印_t<スレッド>」。trace は keep の「MIP-INC 秒 値」の行から。
python to_primal.py res8_s*.jsonl > primal8.jsonl → python ../primalset_20261211/summ.py primal8.jsonl --base def_t4"""
import json
import sys

for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        res = r["result"]
        tr = []
        for k in r.get("keep", []):
            if k.startswith("MIP-INC "):
                _, t, z = k.split()[:3]
                tr.append([float(t), float(z)])
        out = {"problem": r["problem"], "cfg": f"{r['tag']}_t{r['threads']}", "seed": r["seed"], "tl": r["tl"],
               "result": {"objective": res.get("objective"), "first_solution_time": res.get("first_solution_time"), "trace": tr}}
        print(json.dumps(out))
